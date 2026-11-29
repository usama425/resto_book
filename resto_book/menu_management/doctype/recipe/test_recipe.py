# Copyright (c) 2026, Usama Abdullah and contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from resto_book.tests.factories import sample_restaurant


class TestRecipe(FrappeTestCase):
	def setUp(self):
		sample_restaurant()

	def tearDown(self):
		frappe.db.rollback()

	def test_cost_rolls_up_through_prep_recipe(self):
		pizza = frappe.get_doc("Recipe", "Margherita Pizza Recipe")
		sauce = frappe.get_doc("Recipe", "Tomato Sauce")
		sauce_line = next(r for r in pizza.ingredients if r.sub_recipe == "Tomato Sauce")
		self.assertAlmostEqual(flt(sauce_line.unit_cost), flt(sauce.cost_per_unit), places=3)
		self.assertAlmostEqual(
			flt(pizza.cost_per_unit), sum(flt(r.cost) for r in pizza.ingredients), places=2
		)
		self.assertAlmostEqual(
			flt(frappe.db.get_value("Menu Item", "Margherita Pizza", "food_cost")),
			flt(pizza.cost_per_unit),
			delta=0.006,
		)

	def test_a_recipe_cannot_use_itself(self):
		sauce = frappe.get_doc("Recipe", "Tomato Sauce")
		sauce.append("ingredients", {"sub_recipe": "Tomato Sauce", "qty": 1})
		self.assertRaises(frappe.ValidationError, sauce.save)

	def test_one_active_recipe_per_dish(self):
		self.assertRaises(
			frappe.ValidationError,
			frappe.get_doc(
				{
					"doctype": "Recipe",
					"recipe_name": "Second Cola Recipe",
					"recipe_type": "Menu Item",
					"menu_item": "Cola",
					"yield_qty": 1,
					"ingredients": [{"ingredient": "Cola Can", "qty": 1}],
				}
			).insert,
		)
