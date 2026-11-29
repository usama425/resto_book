# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, nowdate

from resto_book.utils import calculations as calc
from resto_book.utils.recipes import consumption, portion_cost
from resto_book.utils.settings import require_outlet
from resto_book.utils.stock import cancel_movements, post_consumption


class WastageEntry(Document):
	def validate(self):
		require_outlet(self)
		if getdate(self.posting_date) > getdate(nowdate()):
			frappe.throw(_("Wastage cannot be recorded in the future."))
		total = 0.0
		for row in self.items:
			if flt(row.qty) <= 0:
				frappe.throw(_("Row {0}: enter a quantity above zero.").format(row.idx))
			if row.item_type == "Ingredient":
				if not row.ingredient:
					frappe.throw(_("Row {0}: choose the ingredient.").format(row.idx))
				row.menu_item = None
				item = frappe.get_cached_value(
					"Ingredient",
					row.ingredient,
					["stock_unit", "valuation_rate", "standard_rate"],
					as_dict=True,
				)
				row.unit = item.stock_unit
				row.cost = calc.money(flt(row.qty) * (flt(item.valuation_rate) or flt(item.standard_rate)))
			else:
				if not row.menu_item:
					frappe.throw(_("Row {0}: choose the dish.").format(row.idx))
				row.ingredient = None
				row.unit = "Portion"
				row.cost = calc.money(flt(row.qty) * portion_cost(row.menu_item))
			total += row.cost
		self.total_cost = calc.money(total)

	def usage(self) -> dict:
		need = {}
		for row in self.items:
			if row.item_type == "Ingredient":
				need[row.ingredient] = need.get(row.ingredient, 0) + flt(row.qty)
		for ingredient, qty in consumption(
			[{"menu_item": r.menu_item, "qty": r.qty} for r in self.items if r.item_type == "Dish"]
		).items():
			need[ingredient] = need.get(ingredient, 0) + qty
		return need

	def on_submit(self):
		cost = post_consumption(
			self, self.usage(), "Wastage", posting_date=self.posting_date, remarks=self.reason
		)
		self.db_set("total_cost", cost, update_modified=False)

	def on_cancel(self):
		cancel_movements(self.doctype, self.name)
