# Copyright (c) 2026, Usama Abdullah and contributors
# See license.txt

import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from resto_book.tests.factories import make_order, pay, sample_restaurant, stock, table


class TestRestaurantOrder(FrappeTestCase):
	def setUp(self):
		self.outlet = sample_restaurant()

	def tearDown(self):
		frappe.db.rollback()

	def test_kitchen_rounds_and_table(self):
		order = make_order(self.outlet, [("Margherita Pizza", 2), ("Cola", 2)])
		self.assertEqual(frappe.db.get_value("Dining Table", table(self.outlet, "T1"), "status"), "Occupied")
		tickets = order.send_to_kitchen()
		stations = sorted(frappe.db.get_value("Kitchen Order", t, "kitchen_station") for t in tickets)
		self.assertEqual(stations, ["Bar", "Hot Kitchen"])
		order.reload()
		self.assertEqual(order.status, "In Kitchen")
		self.assertTrue(all(r.sent_qty == r.qty for r in order.items))

		# a second round only fires the new pizza
		order.items[0].qty = 3
		order.save()
		second = order.send_to_kitchen()
		self.assertEqual(len(second), 1)
		self.assertEqual(frappe.db.get_value("Kitchen Order Item", {"parent": second[0]}, "qty"), 1)

		# reducing a sent dish needs a void reason and produces a VOID ticket
		order.reload()
		order.items[0].qty = 2
		self.assertRaises(frappe.ValidationError, order.save)
		order.reload()
		order.items[0].qty = 2
		order.items[0].void_reason = "Guest changed mind"
		order.save()
		void = order.send_to_kitchen()
		self.assertEqual(frappe.db.get_value("Kitchen Order", void[0], "kot_type"), "Void")

	def test_modifiers_price_and_validation(self):
		choices = json.dumps([{"group": "Steak Doneness", "option": "Medium"}])
		order = make_order(self.outlet, [("Ribeye Steak", 1, choices)], table_no="T2")
		self.assertEqual(order.items[0].modifiers, "Medium")
		bad = json.dumps(
			[{"group": "Steak Doneness", "option": "Rare"}, {"group": "Steak Doneness", "option": "Medium"}]
		)
		self.assertRaises(
			frappe.ValidationError, make_order, self.outlet, [("Ribeye Steak", 1, bad)], table_no="T3"
		)
		extras = json.dumps([{"group": "Burger Extras", "option": "Extra Cheese"}])
		burger = make_order(self.outlet, [("Classic Cheeseburger", 2, extras)], table_no="T4")
		self.assertEqual(flt(burger.items[0].modifier_amount), 1.5)
		self.assertEqual(flt(burger.items[0].amount), 2 * (14.5 + 1.5))

	def test_payment_consumes_stock_and_frees_the_table(self):
		before = stock("Mozzarella", self.outlet)
		order = make_order(self.outlet, [("Margherita Pizza", 2)], table_no="T5")
		order.send_to_kitchen()
		order.reload()
		self.assertRaises(frappe.ValidationError, order.submit)  # not paid yet
		pay(order, "Cash", tendered=50)
		order.reload()
		self.assertEqual(order.status, "Paid")
		self.assertAlmostEqual(before - stock("Mozzarella", self.outlet), 0.24)  # 2 x 120 g
		self.assertGreater(flt(order.food_cost), 0)
		self.assertEqual(flt(order.change_amount), 50 - flt(order.grand_total))
		self.assertEqual(
			frappe.db.get_value("Dining Table", table(self.outlet, "T5"), "status"), "Needs Cleaning"
		)
		self.assertFalse(
			frappe.db.exists(
				"Kitchen Order", {"restaurant_order": order.name, "status": ("in", ("Queued", "In Progress"))}
			)
		)

		order.refund("Wrong table billed")
		self.assertAlmostEqual(stock("Mozzarella", self.outlet), before)

	def test_one_open_order_per_table(self):
		make_order(self.outlet, [("Cola", 1)], table_no="B1")
		self.assertRaises(frappe.ValidationError, make_order, self.outlet, [("Cola", 1)], table_no="B1")

	def test_sold_out_dish_cannot_be_ordered(self):
		self.addCleanup(frappe.clear_document_cache, "Menu Item", "Grilled Salmon")
		frappe.db.set_value("Menu Item", "Grilled Salmon", "available", 0)
		frappe.clear_document_cache("Menu Item", "Grilled Salmon")
		self.assertRaises(
			frappe.ValidationError, make_order, self.outlet, [("Grilled Salmon", 1)], table_no="T6"
		)
