# Copyright (c) 2026, Usama Abdullah and contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from resto_book.tests.factories import sample_restaurant, stock


class TestIngredientStock(FrappeTestCase):
	def setUp(self):
		self.outlet = sample_restaurant()

	def tearDown(self):
		frappe.db.rollback()

	def purchase(self, ingredient, qty, rate):
		doc = frappe.get_doc(
			{
				"doctype": "Ingredient Purchase",
				"outlet": self.outlet,
				"supplier_name": "_Test Supplier",
				"posting_date": nowdate(),
				"items": [{"ingredient": ingredient, "qty": qty, "rate": rate}],
			}
		).insert()
		doc.submit()
		return doc

	def test_moving_average_and_cancel(self):
		start_qty = flt(frappe.db.get_value("Ingredient", "Salmon Fillet", "stock_qty"))
		start_rate = flt(frappe.db.get_value("Ingredient", "Salmon Fillet", "valuation_rate"))
		doc = self.purchase("Salmon Fillet", 5, 30)
		expected = (start_qty * start_rate + 5 * 30) / (start_qty + 5)
		self.assertAlmostEqual(
			flt(frappe.db.get_value("Ingredient", "Salmon Fillet", "valuation_rate")), expected, places=4
		)
		self.assertAlmostEqual(stock("Salmon Fillet", self.outlet), start_qty + 5)
		doc.cancel()
		self.assertAlmostEqual(stock("Salmon Fillet", self.outlet), start_qty)
		self.assertAlmostEqual(
			flt(frappe.db.get_value("Ingredient", "Salmon Fillet", "valuation_rate")), start_rate, places=4
		)

	def test_purchase_units_convert_to_stock_units(self):
		before = stock("Cola Can", self.outlet)
		self.purchase("Cola Can", 2, 12)  # 2 cases of 24
		self.assertAlmostEqual(stock("Cola Can", self.outlet), before + 48)
		self.assertAlmostEqual(flt(frappe.db.get_value("Ingredient", "Cola Can", "last_purchase_rate")), 0.5)

	def test_wastage_of_a_dish_explodes_its_recipe(self):
		before = stock("Beef Mince", self.outlet)
		doc = frappe.get_doc(
			{
				"doctype": "Wastage Entry",
				"outlet": self.outlet,
				"reason": "Dropped / Spilled",
				"items": [{"item_type": "Dish", "menu_item": "Classic Cheeseburger", "qty": 2}],
			}
		).insert()
		doc.submit()
		self.assertAlmostEqual(before - stock("Beef Mince", self.outlet), 0.36)
		self.assertGreater(flt(doc.total_cost), 0)

	def test_stock_count_sets_the_balance(self):
		count = frappe.get_doc(
			{"doctype": "Ingredient Stock Count", "outlet": self.outlet, "ingredient_group": "Seafood"}
		)
		count.get_items()
		row = next(r for r in count.items if r.ingredient == "Salmon Fillet")
		row.counted_qty = 1.25
		count.insert()
		count.submit()
		self.assertAlmostEqual(stock("Salmon Fillet", self.outlet), 1.25)
