"""Recipe costing and theoretical ingredient consumption, through prep (sub-)recipes."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt

from resto_book.utils import calculations as calc
from resto_book.utils.settings import get_settings


def recipe_graph(override: dict | None = None) -> dict:
	"""All recipes as {name: {"yield_qty", "lines"}} for the pure functions. `override` replaces one recipe
	(an unsaved document being validated)."""
	cache = getattr(frappe.local, "resto_recipe_graph", None)
	if cache is None:
		recipes = {
			r.name: {
				"yield_qty": flt(r.yield_qty) or 1,
				"lines": [],
				"menu_item": r.menu_item,
				"type": r.recipe_type,
			}
			for r in frappe.get_all("Recipe", fields=["name", "yield_qty", "menu_item", "recipe_type"])
		}
		for line in frappe.get_all(
			"Recipe Ingredient",
			filters={"parenttype": "Recipe"},
			fields=["parent", "ingredient", "sub_recipe", "qty", "waste_percent"],
			order_by="parent, idx",
		):
			if line.parent in recipes:
				recipes[line.parent]["lines"].append(dict(line))
		cache = frappe.local.resto_recipe_graph = recipes
	if override:
		return {**cache, **override}
	return cache


def reset_cache():
	for key in ("resto_recipe_graph", "resto_unit_costs"):
		if hasattr(frappe.local, key):
			delattr(frappe.local, key)


def unit_costs() -> dict:
	"""Cost of one recipe unit of every ingredient (valuation rate, or the standard rate before any purchase)."""
	cache = getattr(frappe.local, "resto_unit_costs", None)
	if cache is None:
		cache = {}
		for i in frappe.get_all(
			"Ingredient", fields=["name", "valuation_rate", "standard_rate", "recipe_units_per_stock_unit"]
		):
			rate = flt(i.valuation_rate) or flt(i.standard_rate)
			cache[i.name] = rate / (flt(i.recipe_units_per_stock_unit) or 1)
		frappe.local.resto_unit_costs = cache
	return cache


def recipe_for(menu_item: str) -> str | None:
	return frappe.db.get_value(
		"Recipe",
		{"menu_item": menu_item, "recipe_type": "Menu Item", "is_active": 1},
		"name",
		order_by="modified desc",
	)


def check_cycles(name: str, graph: dict):
	try:
		calc.explode_recipe(name, graph[name]["yield_qty"], graph)
	except calc.RecipeCycleError as e:
		frappe.throw(_("A recipe cannot use itself, even through prep recipes: {0}").format(str(e)))


def portion_cost(menu_item: str) -> float:
	recipe = recipe_for(menu_item)
	if not recipe:
		return 0.0
	return calc.recipe_cost(recipe, recipe_graph(), unit_costs())["cost_per_unit"]


def update_menu_item_costing(menu_item: str):
	"""Food cost, food cost %, margin and suggested price on the dish, from its active recipe."""
	if not menu_item or not frappe.db.exists("Menu Item", menu_item):
		return
	settings = get_settings()
	item = frappe.db.get_value("Menu Item", menu_item, ["price", "target_food_cost_percent"], as_dict=True)
	recipe = recipe_for(menu_item)
	cost = calc.recipe_cost(recipe, recipe_graph(), unit_costs())["cost_per_unit"] if recipe else 0.0
	figures = calc.food_cost_figures(
		cost,
		item.price,
		flt(item.target_food_cost_percent) or flt(settings.default_target_food_cost) or 30,
		settings.tax_rate,
		settings.prices_include_tax,
	)
	frappe.db.set_value(
		"Menu Item",
		menu_item,
		{
			"recipe": recipe,
			"food_cost": calc.money(cost),
			"food_cost_percent": figures["food_cost_percent"] if recipe else 0,
			"gross_margin": figures["gross_margin"] if recipe else 0,
			"suggested_price": figures["suggested_price"] if recipe else 0,
		},
		update_modified=False,
	)


def recipes_using(ingredient: str | None = None, sub_recipe: str | None = None) -> set:
	"""Recipes that use an ingredient or prep recipe, directly or through other prep recipes."""
	graph = recipe_graph()
	found, frontier = set(), set()
	for name, recipe in graph.items():
		for line in recipe["lines"]:
			if (ingredient and line.get("ingredient") == ingredient) or (
				sub_recipe and line.get("sub_recipe") == sub_recipe
			):
				frontier.add(name)
	while frontier:
		current = frontier.pop()
		if current in found:
			continue
		found.add(current)
		for name, recipe in graph.items():
			if any(line.get("sub_recipe") == current for line in recipe["lines"]):
				frontier.add(name)
	return found


def refresh_recipe_costs(names) -> int:
	"""Recompute the cost fields of recipes (and their dishes) after ingredient costs changed."""
	reset_cache()
	graph, costs, settings = recipe_graph(), unit_costs(), get_settings()
	count = 0
	for name in sorted(set(names)):
		if name not in graph:
			continue
		recipe = graph[name]
		result = calc.recipe_cost(name, graph, costs)
		line_rows = frappe.get_all(
			"Recipe Ingredient",
			filters={"parent": name, "parenttype": "Recipe"},
			fields=["name"],
			order_by="idx",
		)
		for row, figures in zip(line_rows, calc.line_costs(recipe, graph, costs), strict=False):
			frappe.db.set_value(
				"Recipe Ingredient",
				row.name,
				{
					"gross_qty": figures["gross_qty"],
					"unit_cost": figures["unit_cost"],
					"cost": figures["cost"],
				},
				update_modified=False,
			)
		values = {
			"total_cost": calc.money(result["total_cost"]),
			"cost_per_unit": calc.money(result["cost_per_unit"], 4),
		}
		if recipe.get("menu_item"):
			price = flt(frappe.db.get_value("Menu Item", recipe["menu_item"], "price"))
			target = flt(frappe.db.get_value("Recipe", name, "target_food_cost_percent")) or flt(
				settings.default_target_food_cost
			)
			figures = calc.food_cost_figures(
				result["cost_per_unit"], price, target or 30, settings.tax_rate, settings.prices_include_tax
			)
			values.update(
				{
					"selling_price": price,
					"food_cost_percent": figures["food_cost_percent"],
					"suggested_price": figures["suggested_price"],
				}
			)
		frappe.db.set_value("Recipe", name, values, update_modified=False)
		if recipe.get("menu_item"):
			update_menu_item_costing(recipe["menu_item"])
		count += 1
	return count


def refresh_costs_for_ingredients(ingredients) -> int:
	names = set()
	for ingredient in set(ingredients):
		names |= recipes_using(ingredient=ingredient)
	return refresh_recipe_costs(names) if names else 0


def consumption(lines) -> dict:
	"""Ingredients consumed (in stock units) by sold or wasted dishes.

	lines: {menu_item, qty, modifier_data}. Dishes without a recipe consume nothing; modifier options add or
	remove their ingredient per portion.
	"""
	from resto_book.utils.menu import modifier_groups, parse_choices

	graph = recipe_graph()
	need = defaultdict(float)  # recipe units
	for line in lines:
		qty = flt(line.get("qty"))
		if not qty or not line.get("menu_item"):
			continue
		recipe = recipe_for(line["menu_item"])
		if recipe:
			for ingredient, used in calc.explode_recipe(recipe, qty, graph).items():
				need[ingredient] += used
		choices = parse_choices(line.get("modifier_data"))
		if choices:
			groups = {g["group"]: g for g in modifier_groups(line["menu_item"])}
			for c in choices:
				option = next(
					(o for o in groups.get(c["group"], {}).get("options", []) if o["option"] == c["option"]),
					None,
				)
				if option and option.get("ingredient") and option.get("ingredient_qty"):
					need[option["ingredient"]] += flt(option["ingredient_qty"]) * qty
	factors = {
		i.name: flt(i.recipe_units_per_stock_unit) or 1
		for i in frappe.get_all(
			"Ingredient",
			filters={"name": ("in", list(need) or [""])},
			fields=["name", "recipe_units_per_stock_unit"],
		)
	}
	return {
		ingredient: calc.to_stock_units(qty, factors.get(ingredient, 1))
		for ingredient, qty in need.items()
		if qty
	}
