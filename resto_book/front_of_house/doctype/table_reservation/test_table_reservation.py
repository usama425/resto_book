# Copyright (c) 2026, Usama Abdullah and contributors
# See license.txt

from datetime import timedelta

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, now_datetime, nowdate

from resto_book.tests.factories import sample_restaurant, table


class TestTableReservation(FrappeTestCase):
	def setUp(self):
		self.outlet = sample_restaurant()
		self.day = add_days(nowdate(), 3)

	def tearDown(self):
		frappe.db.rollback()

	def book(self, party=2, time="19:00:00", **values):
		return frappe.get_doc(
			{
				"doctype": "Table Reservation",
				"outlet": self.outlet,
				"guest_name": "_Test Guest",
				"phone": "0300 1234567",
				"party_size": party,
				"reservation_date": self.day,
				"reservation_time": time,
				**values,
			}
		).insert()

	def test_smallest_table_is_assigned(self):
		first = self.book(party=2)
		self.assertEqual(first.status, "Confirmed")
		self.assertIn(
			first.table,
			(
				table(self.outlet, "T5"),
				table(self.outlet, "T6"),
				table(self.outlet, "B1"),
				table(self.outlet, "B2"),
			),
		)
		party = self.book(party=5)
		self.assertIn(party.table, (table(self.outlet, "P1"), table(self.outlet, "P2")))

	def test_double_booking_a_table_is_refused(self):
		first = self.book(party=4, table=table(self.outlet, "T1"))
		self.assertEqual(first.table, table(self.outlet, "T1"))
		self.assertRaises(
			frappe.ValidationError, self.book, party=2, time="19:30:00", table=table(self.outlet, "T1")
		)
		later = self.book(
			party=2, time="21:00:00", table=table(self.outlet, "T1")
		)  # after 90 min + 15 min reset
		self.assertEqual(later.table, table(self.outlet, "T1"))

	def test_seating_opens_an_order(self):
		soon = now_datetime() + timedelta(minutes=30)
		booking = self.book(party=3, reservation_date=soon.date(), time=soon.strftime("%H:%M:00"))
		order = booking.seat()
		booking.reload()
		self.assertEqual(booking.status, "Seated")
		self.assertEqual(frappe.db.get_value("Restaurant Order", order, "covers"), 3)
		self.assertEqual(frappe.db.get_value("Dining Table", booking.table, "status"), "Occupied")

	def test_online_booking_uses_offered_slots(self):
		from resto_book.api import book_table
		from resto_book.utils.reservations import available_slots

		day = getdate(self.day)
		slots = available_slots(self.outlet, day, 2)
		self.assertTrue(slots)
		result = book_table(self.outlet, slots[0]["value"], 2, "_Online Guest", "0300 7654321")
		self.assertTrue(result["reference"].startswith("RES-"))
		doc = frappe.get_doc("Table Reservation", result["reference"])
		self.assertEqual(doc.source, "Online")
		self.assertTrue(doc.table)
		self.assertRaises(
			frappe.ValidationError,
			book_table,
			self.outlet,
			f"{day} 04:00:00",
			2,
			"_Night Owl",
			"0300 1111111",
		)
