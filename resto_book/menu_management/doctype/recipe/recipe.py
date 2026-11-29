# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from resto_book.utils import calculations as calc
from resto_book.utils.recipes import (
	check_cycles,
	recipe_graph,
	recipes_using,
	refresh_recipe_costs,
	reset_cache,
	unit_costs,
	update_menu_item_costing,
)
from resto_book.utils.settings import get_settings


class Recipe(Document):
	def validate(self):
		if flt(self.yield_qty) <= 0:
			frappe.throw(_("The yield must be above zero."))
		if self.recipe_type == "Menu Item":
			if not self.menu_item:
				frappe.throw(_("Choose the dish this recipe makes."))
			other = frappe.db.get_value(
				"Recipe",
				{
					"menu_item": self.menu_item,
					"is_active": 1,
					"recipe_type": "Menu Item",
					"name": ("!=", self.name),
				},
				"name",
			)
			if other and cint(self.is_active):
				frappe.throw(_("{0} already has an active recipe: {1}.").format(self.menu_item, other))
			self.yield_unit = self.yield_unit or "Portion"
		else:
			self.menu_item = None
		self.validate_lines()
		self.calculate()

	def validate_lines(self):
		for row in self.ingredients:
			if bool(row.ingredient) == bool(row.sub_recipe):
				frappe.throw(_("Row {0}: choose either an ingredient or a prep recipe.").format(row.idx))
			if row.sub_recipe == self.name:
				frappe.throw(_("Row {0}: a recipe cannot use itself.").format(row.idx))
			if row.sub_recipe and frappe.db.get_value("Recipe", row.sub_recipe, "recipe_type") != "Prep":
				frappe.throw(_("Row {0}: {1} is not a prep recipe.").format(row.idx, row.sub_recipe))
			if flt(row.qty) <= 0:
				frappe.throw(_("Row {0}: the quantity must be above zero.").format(row.idx))
			if not 0 <= flt(row.waste_percent) < 95:
				frappe.throw(_("Row {0}: trim / loss must be between 0 and 95%.").format(row.idx))
			row.unit = (
				frappe.get_cached_value("Ingredient", row.ingredient, "recipe_unit")
				if row.ingredient
				else frappe.db.get_value("Recipe", row.sub_recipe, "yield_unit")
			)

	def as_graph_entry(self) -> dict:
		return {
			"yield_qty": flt(self.yield_qty) or 1,
			"menu_item": self.menu_item,
			"type": self.recipe_type,
			"lines": [
				{
					"ingredient": r.ingredient,
					"sub_recipe": r.sub_recipe,
					"qty": r.qty,
					"waste_percent": r.waste_percent,
				}
				for r in self.ingredients
			],
		}

	def calculate(self):
		graph = recipe_graph(override={self.name: self.as_graph_entry()})
		check_cycles(self.name, graph)
		costs = unit_costs()
		for row, figures in zip(
			self.ingredients, calc.line_costs(graph[self.name], graph, costs), strict=True
		):
			row.update(figures)
		result = calc.recipe_cost(self.name, graph, costs)
		self.total_cost = calc.money(result["total_cost"])
		self.cost_per_unit = calc.money(result["cost_per_unit"], 4)
		if self.menu_item:
			settings = get_settings()
			self.selling_price = flt(frappe.db.get_value("Menu Item", self.menu_item, "price"))
			figures = calc.food_cost_figures(
				self.cost_per_unit,
				self.selling_price,
				flt(self.target_food_cost_percent) or flt(settings.default_target_food_cost) or 30,
				settings.tax_rate,
				cint(settings.prices_include_tax),
			)
			self.food_cost_percent = figures["food_cost_percent"]
			self.suggested_price = figures["suggested_price"]
		else:
			self.selling_price = self.food_cost_percent = self.suggested_price = 0

	def on_update(self):
		reset_cache()
		before = self.get_doc_before_save()
		if self.menu_item:
			update_menu_item_costing(self.menu_item)
		if before and before.menu_item and before.menu_item != self.menu_item:
			update_menu_item_costing(before.menu_item)
		if self.recipe_type == "Prep":
			parents = recipes_using(sub_recipe=self.name) - {self.name}
			if parents:
				refresh_recipe_costs(parents)

	def on_trash(self):
		users = recipes_using(sub_recipe=self.name) - {self.name}
		if users:
			frappe.throw(_("{0} is used in {1}.").format(self.name, ", ".join(sorted(users)[:5])))

	def after_delete(self):
		reset_cache()
		if self.menu_item:
			update_menu_item_costing(self.menu_item)

	@frappe.whitelist()
	def refresh_costs(self):
		self.check_permission("read")
		refresh_recipe_costs([self.name])
		return True
