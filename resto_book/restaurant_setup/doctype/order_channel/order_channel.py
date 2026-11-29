# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class OrderChannel(Document):
	def validate(self):
		if not 0 <= flt(self.commission_percent) <= 100:
			frappe.throw(_("The commission must be between 0 and 100%."))
		if flt(self.price_markup_percent) < -50 or flt(self.price_markup_percent) > 200:
			frappe.throw(_("The price markup must be between -50% and 200%."))
