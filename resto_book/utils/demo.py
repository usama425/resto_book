"""A small sample restaurant (Settings → Load Sample Data) so the POS, kitchen display, costing and reports
can be tried straight after install. Safe to run more than once: existing records are left alone."""

import frappe
from frappe import _
from frappe.utils import nowdate

from resto_book.utils.settings import default_outlet

INGREDIENTS = [
	# name, group, stock unit, recipe unit, recipe units per stock unit, purchase unit, stock units per purchase unit, standard rate, reorder level, opening purchase qty
	("Beef Ribeye", "Meat", "Kg", "g", 1000, "Kg", 1, 28, 3, 8),
	("Beef Mince", "Meat", "Kg", "g", 1000, "Kg", 1, 12, 4, 10),
	("Chicken Breast", "Poultry", "Kg", "g", 1000, "Kg", 1, 9, 3, 8),
	("Salmon Fillet", "Seafood", "Kg", "g", 1000, "Kg", 1, 24, 2, 5),
	("Mozzarella", "Dairy", "Kg", "g", 1000, "Kg", 1, 11, 2, 6),
	("Cheddar", "Dairy", "Kg", "g", 1000, "Kg", 1, 10, 1, 3),
	("Parmesan", "Dairy", "Kg", "g", 1000, "Kg", 1, 22, 0.5, 2),
	("Cream", "Dairy", "L", "ml", 1000, "L", 1, 4, 1, 4),
	("Eggs", "Dairy", "Nos", "Nos", 1, "Tray", 30, 0.25, 30, 4),
	("Pizza Dough Ball", "Bakery", "Nos", "Nos", 1, "Case", 24, 0.6, 24, 3),
	("Burger Bun", "Bakery", "Nos", "Nos", 1, "Bag", 12, 0.4, 24, 6),
	("Tomatoes", "Produce", "Kg", "g", 1000, "Kg", 1, 2.5, 5, 15),
	("Onions", "Produce", "Kg", "g", 1000, "Bag", 10, 1.2, 3, 2),
	("Potatoes", "Produce", "Kg", "g", 1000, "Bag", 25, 1.1, 10, 2),
	("Romaine Lettuce", "Produce", "Kg", "g", 1000, "Kg", 1, 3, 2, 5),
	("Basil", "Produce", "Bunch", "g", 50, "Bunch", 1, 1.5, 2, 6),
	("Olive Oil", "Oils and Sauces", "L", "ml", 1000, "Bottle", 5, 9, 2, 2),
	("Flour", "Dry Goods", "Kg", "g", 1000, "Bag", 10, 1, 5, 1),
	("Sugar", "Dry Goods", "Kg", "g", 1000, "Kg", 1, 1.2, 2, 5),
	("Dark Chocolate", "Dry Goods", "Kg", "g", 1000, "Kg", 1, 12, 1, 3),
	("Cola Can", "Beverages", "Can", "Can", 1, "Case", 24, 0.5, 24, 4),
]

CATEGORIES = [
	# name, order, course, station, colour
	("Starters", 1, "Starter", "Cold Kitchen", "#06b6d4"),
	("Pizza", 2, "Main", "Hot Kitchen", "#ef4444"),
	("From the Grill", 3, "Main", "Grill", "#f97316"),
	("Desserts", 4, "Dessert", "Pastry", "#a855f7"),
	("Drinks", 5, "Drink", "Bar", "#22c55e"),
]

MODIFIER_GROUPS = {
	"Steak Doneness": (
		1,
		1,
		[
			("Rare", 0, 0, None, 0),
			("Medium Rare", 0, 1, None, 0),
			("Medium", 0, 0, None, 0),
			("Well Done", 0, 0, None, 0),
		],
	),
	"Burger Extras": (0, 0, [("Extra Cheese", 1.5, 0, "Cheddar", 30), ("No Onion", 0, 0, "Onions", -30)]),
}

PREP_RECIPES = {
	# name: (yield, unit, [(ingredient, qty, waste %)])
	"Tomato Sauce": (
		2,
		"L",
		[("Tomatoes", 2000, 10), ("Onions", 300, 10), ("Olive Oil", 60, 0), ("Basil", 20, 0)],
	),
}

DISHES = [
	# name, category, price, prep minutes, modifier groups, veg, recipe lines [(ingredient or "@prep", qty, waste %)]
	(
		"Caesar Salad",
		"Starters",
		9.5,
		8,
		[],
		1,
		[("Romaine Lettuce", 150, 10), ("Parmesan", 20, 0), ("Olive Oil", 15, 0), ("Eggs", 1, 0)],
	),
	(
		"Margherita Pizza",
		"Pizza",
		12,
		12,
		[],
		1,
		[
			("Pizza Dough Ball", 1, 0),
			("@Tomato Sauce", 0.12, 0),
			("Mozzarella", 120, 0),
			("Basil", 3, 0),
			("Olive Oil", 10, 0),
		],
	),
	(
		"Ribeye Steak",
		"From the Grill",
		32,
		18,
		["Steak Doneness"],
		0,
		[("Beef Ribeye", 300, 8), ("Potatoes", 200, 15), ("Olive Oil", 15, 0)],
	),
	(
		"Classic Cheeseburger",
		"From the Grill",
		14.5,
		12,
		["Burger Extras"],
		0,
		[
			("Burger Bun", 1, 0),
			("Beef Mince", 180, 0),
			("Cheddar", 30, 0),
			("Onions", 30, 10),
			("Potatoes", 200, 15),
		],
	),
	(
		"Grilled Salmon",
		"From the Grill",
		24,
		15,
		[],
		0,
		[("Salmon Fillet", 200, 5), ("Potatoes", 150, 15), ("Olive Oil", 10, 0)],
	),
	(
		"Chocolate Fondant",
		"Desserts",
		8,
		14,
		[],
		1,
		[("Dark Chocolate", 60, 0), ("Eggs", 1, 0), ("Sugar", 30, 0), ("Flour", 15, 0), ("Cream", 30, 0)],
	),
	("Cola", "Drinks", 3, 1, [], 1, [("Cola Can", 1, 0)]),
]

TABLES = [
	# number, area, seats, min party, shape, order
	("T1", "Main Hall", 4, 1, "Square", 1),
	("T2", "Main Hall", 4, 1, "Square", 2),
	("T3", "Main Hall", 4, 1, "Square", 3),
	("T4", "Main Hall", 4, 1, "Square", 4),
	("T5", "Main Hall", 2, 1, "Round", 5),
	("T6", "Main Hall", 2, 1, "Round", 6),
	("P1", "Terrace", 6, 3, "Rectangle", 7),
	("P2", "Terrace", 6, 3, "Rectangle", 8),
	("B1", "Bar", 2, 1, "Bar Stool", 9),
	("B2", "Bar", 2, 1, "Bar Stool", 10),
]


def _insert(doc: dict):
	return frappe.get_doc(doc).insert(ignore_permissions=True)


def create_sample_restaurant() -> list[str]:
	outlet = default_outlet()
	if not outlet:
		frappe.throw(_("Create a Restaurant Outlet first."))
	created = []
	for (
		name,
		group,
		stock_unit,
		recipe_unit,
		factor,
		purchase_unit,
		per_purchase,
		rate,
		reorder,
		_qty,
	) in INGREDIENTS:
		if not frappe.db.exists("Ingredient", name):
			_insert(
				{
					"doctype": "Ingredient",
					"ingredient_name": name,
					"ingredient_group": group,
					"stock_unit": stock_unit,
					"recipe_unit": recipe_unit,
					"recipe_units_per_stock_unit": factor,
					"purchase_unit": purchase_unit,
					"stock_units_per_purchase_unit": per_purchase,
					"standard_rate": rate,
					"reorder_level": reorder,
				}
			)
			created.append(_("Ingredient {0}").format(name))
	for name, order, course, station, color in CATEGORIES:
		if not frappe.db.exists("Menu Category", name):
			_insert(
				{
					"doctype": "Menu Category",
					"category_name": name,
					"display_order": order,
					"course": course,
					"kitchen_station": station if frappe.db.exists("Kitchen Station", station) else None,
					"color": color,
				}
			)
			created.append(_("Category {0}").format(name))
	for name, (min_select, max_select, options) in MODIFIER_GROUPS.items():
		if not frappe.db.exists("Modifier Group", name):
			_insert(
				{
					"doctype": "Modifier Group",
					"group_name": name,
					"min_select": min_select,
					"max_select": max_select,
					"options": [
						{
							"option_name": o,
							"price_delta": p,
							"is_default": d,
							"ingredient": i,
							"ingredient_qty": q,
						}
						for o, p, d, i, q in options
					],
				}
			)
			created.append(_("Modifier group {0}").format(name))
	for name, (yield_qty, unit, lines) in PREP_RECIPES.items():
		if not frappe.db.exists("Recipe", name):
			_insert(
				{
					"doctype": "Recipe",
					"recipe_name": name,
					"recipe_type": "Prep",
					"yield_qty": yield_qty,
					"yield_unit": unit,
					"ingredients": [{"ingredient": i, "qty": q, "waste_percent": w} for i, q, w in lines],
				}
			)
			created.append(_("Prep recipe {0}").format(name))
	for name, category, price, minutes, groups, veg, lines in DISHES:
		if not frappe.db.exists("Menu Item", name):
			_insert(
				{
					"doctype": "Menu Item",
					"item_name": name,
					"category": category,
					"price": price,
					"prep_minutes": minutes,
					"is_vegetarian": veg,
					"modifier_groups": [{"modifier_group": g} for g in groups],
				}
			)
			created.append(_("Dish {0}").format(name))
		recipe_name = f"{name} Recipe"
		if not frappe.db.exists("Recipe", recipe_name):
			_insert(
				{
					"doctype": "Recipe",
					"recipe_name": recipe_name,
					"recipe_type": "Menu Item",
					"menu_item": name,
					"yield_qty": 1,
					"yield_unit": "Portion",
					"prep_minutes": minutes,
					"ingredients": [
						{"sub_recipe": i[1:], "qty": q, "waste_percent": w}
						if i.startswith("@")
						else {"ingredient": i, "qty": q, "waste_percent": w}
						for i, q, w in lines
					],
				}
			)
	for number, area, seats, min_party, shape, order in TABLES:
		if not frappe.db.exists("Dining Table", f"{outlet} - {number}"):
			_insert(
				{
					"doctype": "Dining Table",
					"outlet": outlet,
					"table_number": number,
					"area": area,
					"seats": seats,
					"min_party": min_party,
					"shape": shape,
					"sort_order": order,
				}
			)
			created.append(_("Table {0}").format(number))
	if not frappe.db.exists("Ingredient Ledger Entry", {"outlet": outlet}):
		purchase = frappe.get_doc(
			{
				"doctype": "Ingredient Purchase",
				"outlet": outlet,
				"supplier_name": _("Opening Stock"),
				"posting_date": nowdate(),
				"items": [
					{"ingredient": name, "qty": qty, "rate": rate * per_purchase}
					for name, _g, _s, _r, _f, _p, per_purchase, rate, _o, qty in INGREDIENTS
				],
			}
		)
		purchase.flags.ignore_permissions = True
		purchase.insert()
		purchase.submit()
		created.append(_("Opening stock {0}").format(purchase.name))
	return created
