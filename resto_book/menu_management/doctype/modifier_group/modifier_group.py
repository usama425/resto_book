# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class ModifierGroup(Document):
	def validate(self):
		if cint(self.min_select) < 0 or cint(self.max_select) < 0:
			frappe.throw(_("Minimum and maximum choices cannot be negative."))
		if cint(self.max_select) and cint(self.min_select) > cint(self.max_select):
			frappe.throw(_("The minimum cannot be above the maximum."))
		names = [(r.option_name or "").strip() for r in self.options]
		if len(names) != len(set(names)):
			frappe.throw(_("Option names must be unique within the group."))
		if cint(self.max_select) and sum(1 for r in self.options if r.is_default) > cint(self.max_select):
			frappe.throw(_("More options are marked default than the group allows."))
		if cint(self.min_select) > len(self.options):
			frappe.throw(_("The group has fewer options than its minimum choices."))
		for row in self.options:
			if row.ingredient_qty and not row.ingredient:
				frappe.throw(_("Row {0}: choose the ingredient the option uses.").format(row.idx))
