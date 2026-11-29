# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate

from resto_book.utils import calculations as calc
from resto_book.utils.settings import require_outlet
from resto_book.utils.stock import cancel_movements, outlet_qty, post_movement


class IngredientStockCount(Document):
	def validate(self):
		require_outlet(self)
		if getdate(self.count_date) > getdate(nowdate()):
			frappe.throw(_("A count cannot be dated in the future."))
		seen = set()
		for row in self.items:
			if row.ingredient in seen:
				frappe.throw(_("Row {0}: {1} is counted twice.").format(row.idx, row.ingredient))
			seen.add(row.ingredient)
			if flt(row.counted_qty) < 0:
				frappe.throw(_("Row {0}: the counted quantity cannot be negative.").format(row.idx))
		self.calculate()

	def calculate(self):
		variance = 0.0
		with_difference = 0
		for row in self.items:
			item = frappe.get_cached_value(
				"Ingredient", row.ingredient, ["stock_unit", "valuation_rate", "standard_rate"], as_dict=True
			)
			row.unit = item.stock_unit
			row.system_qty = flt(outlet_qty(row.ingredient, self.outlet), 6)
			row.difference = flt(flt(row.counted_qty) - row.system_qty, 6)
			row.valuation_rate = flt(item.valuation_rate) or flt(item.standard_rate)
			row.difference_value = calc.money(row.difference * row.valuation_rate)
			variance += row.difference_value
			with_difference += int(abs(row.difference) > 1e-9)
		self.total_variance_value = calc.money(variance)
		self.items_with_variance = with_difference

	def before_submit(self):
		if not self.items:
			frappe.throw(_("Add the counted items first (Get Items)."))

	def on_submit(self):
		for row in self.items:
			if abs(flt(row.difference)) > 1e-9:
				post_movement(
					ingredient=row.ingredient,
					outlet=self.outlet,
					qty=row.difference,
					reason="Stock Count",
					voucher_type=self.doctype,
					voucher_no=self.name,
					posting_date=self.count_date,
				)

	def on_cancel(self):
		cancel_movements(self.doctype, self.name)

	@frappe.whitelist()
	def get_items(self):
		"""Every active ingredient (of the chosen group) with what the system expects on the shelf."""
		self.check_permission("write")
		filters = {"is_active": 1}
		if self.ingredient_group:
			filters["ingredient_group"] = self.ingredient_group
		counted = {r.ingredient: r.counted_qty for r in self.items}
		self.set("items", [])
		for name in frappe.get_all(
			"Ingredient", filters=filters, pluck="name", order_by="ingredient_group, name"
		):
			expected = flt(outlet_qty(name, self.outlet), 6)
			self.append(
				"items",
				{
					"ingredient": name,
					"system_qty": expected,
					"counted_qty": counted.get(name, max(expected, 0)),
				},
			)
		self.calculate()
		return [row.as_dict() for row in self.items]
