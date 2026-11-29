# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class RestaurantPaymentMethod(Document):
	def validate(self):
		self.is_cash = int(self.payment_type == "Cash")
		if not 0 <= flt(self.fee_percent) <= 100:
			frappe.throw(_("The processing fee must be between 0 and 100%."))
