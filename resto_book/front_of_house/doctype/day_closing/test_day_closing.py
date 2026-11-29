# Copyright (c) 2026, Usama Abdullah and contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from resto_book.tests.factories import make_order, pay, sample_restaurant


class TestDayClosing(FrappeTestCase):
	def setUp(self):
		self.outlet = sample_restaurant()

	def tearDown(self):
		frappe.db.rollback()

	def test_sales_payments_and_cash_count(self):
		cash = pay(make_order(self.outlet, [("Margherita Pizza", 1)], table_no="T1"), "Cash", tendered=100)
		card = pay(make_order(self.outlet, [("Grilled Salmon", 1)], table_no="T2"), "Card")
		closing = frappe.get_doc(
			{
				"doctype": "Day Closing",
				"outlet": self.outlet,
				"business_date": cash.business_date,
				"opening_float": 100,
			}
		).insert()
		self.assertEqual(closing.orders_count, 2)
		self.assertAlmostEqual(flt(closing.total_billed), flt(cash.grand_total) + flt(card.grand_total))
		methods = {r.payment_method: r for r in closing.payments}
		self.assertAlmostEqual(flt(methods["Cash"].expected_amount), flt(cash.grand_total))
		self.assertAlmostEqual(flt(closing.expected_cash), 100 + flt(cash.grand_total))
		# the drawer is counted 1.00 short
		target = 100 + flt(cash.grand_total) - 1
		for row in closing.denominations:
			row.count = 0
		closing.denominations[-1].count = round(target / flt(closing.denominations[-1].denomination))
		closing.save()
		self.assertAlmostEqual(
			flt(closing.over_short), flt(closing.counted_cash) - flt(closing.expected_cash)
		)
		closing.submit()
		# the day is locked
		self.assertRaises(
			frappe.ValidationError,
			make_order,
			self.outlet,
			[("Cola", 1)],
			table_no="T3",
			business_date=cash.business_date,
		)

	def test_open_orders_block_the_closing(self):
		order = make_order(self.outlet, [("Cola", 1)], table_no="B2")
		closing = frappe.get_doc(
			{"doctype": "Day Closing", "outlet": self.outlet, "business_date": order.business_date}
		).insert()
		self.assertEqual(closing.open_orders, 1)
		self.assertRaises(frappe.ValidationError, closing.submit)
