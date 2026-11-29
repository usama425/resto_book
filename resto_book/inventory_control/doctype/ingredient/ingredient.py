# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from resto_book.utils import calculations as calc


class Ingredient(Document):
	def validate(self):
		self.ingredient_name = (self.ingredient_name or "").strip()
		for field in ("recipe_units_per_stock_unit", "stock_units_per_purchase_unit"):
			if flt(self.get(field)) <= 0:
				frappe.throw(_("{0} must be above zero.").format(_(self.meta.get_label(field))))
		for field in ("reorder_level", "reorder_qty", "standard_rate"):
			if flt(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(field))))
		if (
			not self.is_new()
			and self.has_value_changed("stock_unit")
			and frappe.db.exists("Ingredient Ledger Entry", {"ingredient": self.name, "is_cancelled": 0})
		):
			frappe.throw(_("The stock unit cannot change once the ingredient has stock movements."))
		self.stock_status = calc.stock_status(self.stock_qty, self.reorder_level)

	def on_update(self):
		if self.has_value_changed("standard_rate") or self.has_value_changed("recipe_units_per_stock_unit"):
			from resto_book.utils.recipes import refresh_costs_for_ingredients

			refresh_costs_for_ingredients([self.name])

	def on_trash(self):
		if frappe.db.exists("Ingredient Ledger Entry", {"ingredient": self.name}):
			frappe.throw(
				_("{0} has stock movements and cannot be deleted. Deactivate it instead.").format(self.name)
			)
		frappe.db.delete("Ingredient Stock", {"ingredient": self.name})

	@frappe.whitelist()
	def get_stock_by_outlet(self):
		self.check_permission("read")
		return frappe.get_all(
			"Ingredient Stock",
			filters={"ingredient": self.name},
			fields=["outlet", "actual_qty", "last_updated"],
			order_by="outlet",
		)
