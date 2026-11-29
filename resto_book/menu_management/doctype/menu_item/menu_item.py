# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_time

from resto_book.utils.recipes import reset_cache, update_menu_item_costing


class MenuItem(Document):
	def validate(self):
		self.item_name = (self.item_name or "").strip()
		if flt(self.price) < 0:
			frappe.throw(_("The menu price cannot be negative."))
		if bool(self.available_from) != bool(self.available_to):
			frappe.throw(_("Set both the start and end of the ordering window, or neither."))
		if self.available_from and get_time(self.available_from) == get_time(self.available_to):
			frappe.throw(_("The ordering window cannot start and end at the same time."))
		seen = set()
		for row in self.channel_prices:
			if row.order_channel in seen:
				frappe.throw(_("Channel {0} has two prices.").format(row.order_channel))
			if flt(row.price) <= 0:
				frappe.throw(_("Row {0}: the channel price must be above zero.").format(row.idx))
			seen.add(row.order_channel)
		groups = [r.modifier_group for r in self.modifier_groups]
		if len(groups) != len(set(groups)):
			frappe.throw(_("A modifier group is listed twice."))
		if self.is_vegan:
			self.is_vegetarian = 1

	def on_update(self):
		reset_cache()
		if self.has_value_changed("price") or self.has_value_changed("target_food_cost_percent"):
			update_menu_item_costing(self.name)

	@frappe.whitelist()
	def refresh_costing(self):
		self.check_permission("read")
		from resto_book.utils.recipes import recipe_for, refresh_recipe_costs

		recipe = recipe_for(self.name)
		if recipe:
			refresh_recipe_costs([recipe])
		else:
			update_menu_item_costing(self.name)
		return True
