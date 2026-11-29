# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_time


class RestaurantOutlet(Document):
	def validate(self):
		self.outlet_name = (self.outlet_name or "").strip()
		seen = set()
		for row in self.opening_hours:
			if get_time(row.opens_at) == get_time(row.closes_at):
				frappe.throw(_("Row {0}: opening and closing times are the same.").format(row.idx))
			key = (row.weekday, str(row.opens_at))
			if key in seen:
				frappe.throw(_("Row {0}: {1} is listed twice.").format(row.idx, _(row.weekday)))
			seen.add(key)

	def on_update(self):
		if not frappe.db.get_single_value("RestoBook Settings", "default_outlet"):
			frappe.db.set_single_value("RestoBook Settings", "default_outlet", self.name)
