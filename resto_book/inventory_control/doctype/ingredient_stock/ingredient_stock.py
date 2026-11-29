# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class IngredientStock(Document):
	"""Running balance of one ingredient at one outlet (kept by resto_book.utils.stock)."""

	def autoname(self):
		self.name = f"{self.ingredient} @ {self.outlet}"
