# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate

from resto_book.utils import calculations as calc
from resto_book.utils.recipes import refresh_costs_for_ingredients
from resto_book.utils.settings import require_outlet
from resto_book.utils.stock import cancel_movements, post_movement


class IngredientPurchase(Document):
	def validate(self):
		require_outlet(self)
		if getdate(self.posting_date) > getdate(nowdate()):
			frappe.throw(_("A delivery cannot be received in the future."))
		total = 0.0
		for row in self.items:
			item = frappe.get_cached_value(
				"Ingredient",
				row.ingredient,
				["purchase_unit", "stock_unit", "stock_units_per_purchase_unit", "is_active"],
				as_dict=True,
			)
			if not item.is_active:
				frappe.throw(_("Row {0}: {1} is inactive.").format(row.idx, row.ingredient))
			if flt(row.qty) <= 0 or flt(row.rate) < 0:
				frappe.throw(_("Row {0}: enter a quantity above zero and a rate.").format(row.idx))
			row.purchase_unit = item.purchase_unit
			row.stock_unit = item.stock_unit
			row.stock_qty = flt(flt(row.qty) * (flt(item.stock_units_per_purchase_unit) or 1), 6)
			row.amount = calc.money(flt(row.qty) * flt(row.rate))
			total += row.amount
		self.total_amount = calc.money(total)

	def on_submit(self):
		for row in self.items:
			factor = (
				flt(frappe.get_cached_value("Ingredient", row.ingredient, "stock_units_per_purchase_unit"))
				or 1
			)
			post_movement(
				ingredient=row.ingredient,
				outlet=self.outlet,
				qty=row.stock_qty,
				rate=flt(row.rate) / factor,
				reason="Purchase",
				voucher_type=self.doctype,
				voucher_no=self.name,
				posting_date=self.posting_date,
				remarks=_("From {0}").format(self.supplier_name),
			)
		refresh_costs_for_ingredients([r.ingredient for r in self.items])

	def on_cancel(self):
		cancel_movements(self.doctype, self.name)
		refresh_costs_for_ingredients([r.ingredient for r in self.items])
