# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class MenuCategory(Document):
	def validate(self):
		self.category_name = (self.category_name or "").strip()
