# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class IngredientLedgerEntry(Document):
	"""One stock movement. Written by the system; never edited."""

	def on_trash(self):
		if not frappe.flags.in_uninstall and not frappe.flags.in_test:
			frappe.throw(_("Stock movements cannot be deleted. Cancel the document that made them."))
