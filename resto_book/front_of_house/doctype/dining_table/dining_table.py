# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from resto_book.utils.orders import open_order_on_table, set_table_status


class DiningTable(Document):
	def autoname(self):
		self.table_number = (self.table_number or "").strip()
		self.name = f"{self.outlet} - {self.table_number}"

	def validate(self):
		if cint(self.seats) < 1:
			frappe.throw(_("A table needs at least one seat."))
		if cint(self.min_party) < 1:
			self.min_party = 1
		if cint(self.min_party) > cint(self.seats):
			frappe.throw(_("The smallest party cannot be larger than the table."))
		self.area = (self.area or "").strip() or _("Main Hall")

	def on_trash(self):
		if open_order_on_table(self.name):
			frappe.throw(_("This table has an open order."))

	@frappe.whitelist()
	def set_floor_status(self, status: str):
		"""Floor plan actions: mark a table clean (available) or take it out of service."""
		self.check_permission("write")
		if status not in ("Available", "Needs Cleaning", "Out of Service"):
			frappe.throw(_("Use the order to occupy a table."))
		order = open_order_on_table(self.name)
		if order:
			frappe.throw(_("Table {0} has an open order ({1}).").format(self.table_number, order))
		set_table_status(self.name, status)
		return status
