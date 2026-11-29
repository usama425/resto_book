# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class RestoBookSettings(Document):
	def validate(self):
		for field in (
			"tax_rate",
			"service_charge_percent",
			"max_cashier_discount_percent",
			"default_target_food_cost",
		):
			if not 0 <= flt(self.get(field)) <= 100:
				frappe.throw(_("{0} must be between 0 and 100.").format(_(self.meta.get_label(field))))
		if flt(self.round_total_to) < 0:
			frappe.throw(_("Rounding cannot be negative."))
		if cint(self.late_after_minutes) <= cint(self.warn_after_minutes):
			frappe.throw(_("A ticket must turn amber before it is late."))
		for field in ("slot_minutes", "dining_minutes"):
			if cint(self.get(field)) < 5:
				frappe.throw(_("{0} must be at least 5 minutes.").format(_(self.meta.get_label(field))))
		values = []
		for line in (self.denominations or "").splitlines():
			line = line.strip()
			if not line:
				continue
			if flt(line) <= 0:
				frappe.throw(_("Cash denominations must be positive numbers (one per line)."))
			values.append(flt(line))
		self.denominations = "\n".join(
			str(v).rstrip("0").rstrip(".") if "." in str(v) else str(v)
			for v in sorted(set(values), reverse=True)
		)

	@frappe.whitelist()
	def load_sample_data(self):
		self.check_permission("write")
		from resto_book.utils.demo import create_sample_restaurant

		return create_sample_restaurant()
