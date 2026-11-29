# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, now_datetime

from resto_book.utils import calculations as calc
from resto_book.utils import kitchen
from resto_book.utils.settings import get_settings


class KitchenOrder(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if not before or before.status == self.status:
			return
		if not self.flags.get("auto_closed") and not calc.can_transition(
			calc.KOT_FLOW, before.status, self.status
		):
			frappe.throw(_("A ticket cannot go from {0} to {1}.").format(_(before.status), _(self.status)))
		# status changed from the form rather than the kitchen display: fill the timestamps
		now = now_datetime()
		if self.status == "In Progress" and not self.started_on:
			self.started_on = now
		if self.status == "Ready" and not self.ready_on:
			self.ready_on = now
			self.prep_minutes = calc.minutes_between(self.fired_on, now)
			self.is_late = int(self.prep_minutes >= (cint(get_settings().late_after_minutes) or 15))
		if self.status == "Served" and not self.served_on:
			self.served_on = now

	def on_update(self):
		if self.flags.get("in_insert"):
			return
		before = self.get_doc_before_save()
		if before and before.status == self.status:
			return
		if self.restaurant_order and frappe.db.exists("Restaurant Order", self.restaurant_order):
			kitchen.sync_order(self.restaurant_order)
		kitchen.publish(self)
		if self.status == "Ready" and not self.flags.get("auto_closed"):
			kitchen.notify_ready(self)
