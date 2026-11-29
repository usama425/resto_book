# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""A guest's order: open while the table eats (items are sent to the kitchen in rounds), submitted when paid.

Submitting books the theoretical ingredient consumption from the recipes and frees the table. Cancelling a
paid order is a refund: stock comes back and the sale drops out of the day. An open order that is abandoned
is voided instead (void tickets tell the kitchen to stop).
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, now_datetime

from resto_book.utils import calculations as calc
from resto_book.utils import kitchen, stock
from resto_book.utils.menu import channel_rate, orderable, price_choices
from resto_book.utils.notify import broadcast
from resto_book.utils.orders import (
	OPEN_STATUSES,
	assert_day_open,
	business_date_for,
	next_number,
	open_order_on_table,
	release_table,
	set_table_status,
	table_label,
)
from resto_book.utils.permissions import is_manager, require_roles
from resto_book.utils.recipes import consumption, portion_cost
from resto_book.utils.settings import get_settings, require_outlet


class RestaurantOrder(Document):
	def before_insert(self):
		require_outlet(self)
		self.opened_on = self.opened_on or now_datetime()
		self.business_date = business_date_for(self.outlet, self.opened_on)
		if cint(get_settings().daily_order_numbers):
			self.order_no = next_number("Restaurant Order", "order_no", self.outlet, self.business_date)
		self.status = "Open"
		self.kitchen_status = "Not Sent"

	def validate(self):
		if self.status == "Cancelled" and self.docstatus == 0 and not self.flags.get("voiding"):
			frappe.throw(_("This order was voided and cannot be changed."))
		if self.business_date:
			assert_day_open(self.outlet, self.business_date)
		self.validate_type()
		self.validate_table()
		self.validate_items()
		self.validate_discount()
		self.calculate()
		self.set_title()

	def validate_type(self):
		if self.order_channel:
			channel = frappe.get_cached_value(
				"Order Channel", self.order_channel, ["order_type", "is_active"], as_dict=True
			)
			if not channel or not channel.is_active:
				frappe.throw(_("Channel {0} is not active.").format(self.order_channel))
			if channel.order_type != self.order_type:
				frappe.throw(
					_("Channel {0} is for {1} orders.").format(self.order_channel, _(channel.order_type))
				)
		if self.order_type != "Dine-in":
			self.table = None
			self.covers = 0
		if self.order_type == "Delivery" and not self.delivery_address and self.docstatus == 1:
			frappe.throw(_("Enter the delivery address."))
		if cint(self.covers) < 0:
			frappe.throw(_("The number of guests cannot be negative."))

	def validate_table(self):
		if not self.table:
			return
		table = frappe.db.get_value(
			"Dining Table", self.table, ["outlet", "is_active", "status", "seats"], as_dict=True
		)
		if not table or table.outlet != self.outlet or not table.is_active:
			frappe.throw(
				_("Table {0} is not an active table of {1}.").format(table_label(self.table), self.outlet)
			)
		if self.docstatus == 0 and self.status in OPEN_STATUSES:
			other = open_order_on_table(self.table, exclude=self.name)
			if other:
				frappe.throw(
					_("Table {0} already has an open order ({1}).").format(table_label(self.table), other),
					title=_("Table Taken"),
				)
			if table.status == "Out of Service":
				frappe.throw(_("Table {0} is out of service.").format(table_label(self.table)))

	def validate_items(self):
		keep = []
		for row in self.items:
			if not row.menu_item:
				continue
			if flt(row.qty) < 0:
				frappe.throw(_("Row {0}: the quantity cannot be negative.").format(row.idx))
			if flt(row.qty) == 0 and flt(row.sent_qty) == 0:
				continue  # never sent: just drop it
			item = frappe.get_cached_value(
				"Menu Item", row.menu_item, ["item_name", "course", "kitchen_station"], as_dict=True
			)
			if flt(row.qty) > flt(row.sent_qty) and self.docstatus == 0:
				ok, reason = orderable(row.menu_item)
				if not ok:
					frappe.throw(reason, title=_("Not Available"))
			if flt(row.sent_qty) == 0 or not flt(row.rate):
				row.rate = channel_rate(row.menu_item, self.order_channel)
			row.update(price_choices(row.menu_item, row.modifier_data))
			row.item_name = row.item_name or item.item_name
			row.course = row.course or item.course
			row.kitchen_station = row.kitchen_station or item.kitchen_station
			if flt(row.qty) < flt(row.sent_qty) and self.docstatus == 0:
				if not row.void_reason:
					frappe.throw(
						_(
							"Row {0}: {1} was already sent to the kitchen. Give a void reason to reduce it."
						).format(row.idx, row.item_name)
					)
				require_roles("Restaurant Cashier", action=_("void dishes the kitchen has started"))
			row.amount = calc.line_amount(row.qty, row.rate, row.modifier_amount)
			keep.append(row)
		self.set("items", keep)
		for idx, row in enumerate(self.items, start=1):
			row.idx = idx

	def validate_discount(self):
		if not flt(self.discount_value):
			self.discount_reason = self.discount_reason or None
			return
		if not self.discount_reason:
			frappe.throw(_("Give a reason for the discount."))
		items_total = sum(calc.line_amount(r.qty, r.rate, r.modifier_amount) for r in self.items)
		percent = (
			flt(self.discount_value)
			if self.discount_type == "Percent"
			else calc.pct(self.discount_value, items_total)
		)
		limit = flt(get_settings().max_cashier_discount_percent)
		if percent > limit + 1e-9 and not is_manager():
			frappe.throw(
				_("Discounts above {0}% need a Restaurant Manager.").format(limit), frappe.PermissionError
			)

	def calculate(self):
		settings = get_settings()
		apply_service = flt(settings.service_charge_percent) > 0 and (
			settings.service_charge_on == "All Orders" or self.order_type == "Dine-in"
		)
		totals = calc.order_totals(
			[{"qty": r.qty, "rate": r.rate, "modifier_amount": r.modifier_amount} for r in self.items],
			discount_type=self.discount_type or "Percent",
			discount_value=self.discount_value,
			service_charge_percent=settings.service_charge_percent,
			apply_service_charge=apply_service,
			tax_rate=settings.tax_rate,
			prices_include_tax=cint(settings.prices_include_tax),
			round_to=settings.round_total_to,
		)
		net_sales = totals.pop("net_sales")
		self.update(totals)
		cash_methods = set(frappe.get_all("Restaurant Payment Method", filters={"is_cash": 1}, pluck="name"))
		result = calc.settle_payments(
			self.grand_total,
			self.tip_amount,
			[
				{"amount": p.amount, "tendered": p.tendered, "is_cash": p.payment_method in cash_methods}
				for p in self.payments
			],
		)
		for row, settled in zip(self.payments, result["payments"], strict=True):
			row.amount, row.change_given = settled["amount"], settled["change"]
			row.is_cash = int(row.payment_method in cash_methods)
		self.paid_amount = result["paid_amount"]
		self.change_amount = result["change_amount"]
		self.outstanding_amount = result["outstanding_amount"]
		if result["overpaid"] > 0.005:
			frappe.throw(
				_(
					"The payments are {0} more than the bill and tip. Record the extra as a tip or reduce a payment."
				).format(frappe.format(result["overpaid"], "Currency"))
			)
		commission = (
			flt(frappe.get_cached_value("Order Channel", self.order_channel, "commission_percent"))
			if self.order_channel
			else 0
		)
		self.commission_amount = calc.money(net_sales * commission / 100)
		self.net_revenue = calc.money(net_sales - self.commission_amount)

	def set_title(self):
		where = _("Table {0}").format(table_label(self.table)) if self.table else _(self.order_type)
		self.title = f"{where} · #{self.order_no}" if self.order_no else where

	def on_update(self):
		if self.docstatus != 0 or self.status not in OPEN_STATUSES:
			return
		before = self.get_doc_before_save()
		if before and before.table and before.table != self.table:
			release_table(before.table, self.name, status="Available")
		if self.table and frappe.db.get_value("Dining Table", self.table, "current_order") != self.name:
			set_table_status(self.table, "Occupied", self.name)
		broadcast("resto_order_update", {"order": self.name, "status": self.status, "table": self.table})

	def before_submit(self):
		if self.status == "Cancelled":
			frappe.throw(_("A voided order cannot be billed."))
		if not any(flt(r.qty) > 0 for r in self.items):
			frappe.throw(_("There is nothing to bill on this order."))
		if flt(self.outstanding_amount) > 0.005:
			frappe.throw(
				_("{0} is still to be paid.").format(frappe.format(self.outstanding_amount, "Currency")),
				title=_("Not Fully Paid"),
			)

	def on_submit(self):
		now = now_datetime()
		lines = [r for r in self.items if flt(r.qty) > 0]
		cost = stock.post_consumption(
			self,
			consumption(
				[{"menu_item": r.menu_item, "qty": r.qty, "modifier_data": r.modifier_data} for r in lines]
			),
			"Sale",
			posting_date=self.business_date,
		)
		for row in lines:
			frappe.db.set_value(
				"Restaurant Order Item",
				row.name,
				"food_cost",
				calc.money(portion_cost(row.menu_item) * flt(row.qty)),
				update_modified=False,
			)
		net_sales = flt(self.grand_total) - flt(self.tax_amount) - flt(self.rounding_adjustment)
		self.db_set(
			{
				"status": "Paid",
				"closed_on": now,
				"duration_minutes": int(calc.minutes_between(self.opened_on, now)),
				"food_cost": cost,
				"food_cost_percent": round(calc.pct(cost, net_sales), 2),
			},
			update_modified=False,
		)
		kitchen.close_tickets(self.name)
		release_table(self.table, self.name)
		if self.reservation:
			frappe.db.set_value(
				"Table Reservation", self.reservation, "status", "Completed", update_modified=False
			)
		broadcast("resto_order_update", {"order": self.name, "status": "Paid", "table": self.table})

	def before_cancel(self):
		assert_day_open(self.outlet, self.business_date)
		if not self.cancellation_reason:
			frappe.throw(_("Give a reason for refunding this order (use Refund)."))
		require_roles(action=_("refund a paid order"))

	def on_cancel(self):
		stock.cancel_movements(self.doctype, self.name)
		self.db_set("status", "Cancelled", update_modified=False)
		kitchen.cancel_open_tickets(self.name)
		release_table(self.table, self.name, status="Available")
		broadcast("resto_order_update", {"order": self.name, "status": "Cancelled", "table": self.table})

	def on_trash(self):
		if frappe.db.exists("Kitchen Order", {"restaurant_order": self.name}):
			frappe.throw(_("This order has been sent to the kitchen. Void it instead of deleting it."))
		release_table(self.table, self.name, status="Available")

	# ------------------------------------------------------------ actions
	@frappe.whitelist()
	def send_to_kitchen(self):
		self.check_permission("write")
		return kitchen.send_to_kitchen(self)

	@frappe.whitelist()
	def mark_served(self):
		self.check_permission("write")
		for name in frappe.get_all(
			"Kitchen Order",
			filters={"restaurant_order": self.name, "status": "Ready", "kot_type": "New"},
			pluck="name",
		):
			kitchen.set_ticket_status(frappe.get_doc("Kitchen Order", name), "Served")
		kitchen.sync_order(self.name)
		return True

	@frappe.whitelist()
	def void_order(self, reason: str):
		"""Abandon an open order: void what the kitchen was sent and free the table."""
		self.check_permission("write")
		require_roles("Restaurant Cashier", action=_("void an order"))
		if self.docstatus != 0 or self.status not in OPEN_STATUSES:
			frappe.throw(_("Only open orders can be voided."))
		if not reason:
			frappe.throw(_("Give a reason."))
		for row in self.items:
			if flt(row.sent_qty) > 0:
				row.void_reason = row.void_reason or reason
			row.qty = 0
		self.cancellation_reason = reason
		self.save()
		self.reload()
		if any(flt(r.sent_qty) > 0 for r in self.items):
			kitchen.send_to_kitchen(self)
		kitchen.cancel_open_tickets(self.name)
		self.db_set("status", "Cancelled")
		release_table(self.table, self.name, status="Available")
		broadcast("resto_order_update", {"order": self.name, "status": "Cancelled", "table": self.table})
		return True

	@frappe.whitelist()
	def refund(self, reason: str):
		"""Cancel a paid order as a refund (manager only)."""
		require_roles(action=_("refund a paid order"))
		if self.docstatus != 1:
			frappe.throw(_("Only paid orders can be refunded."))
		if not reason:
			frappe.throw(_("Give a reason."))
		self.db_set("cancellation_reason", reason)
		self.cancel()
		return True

	@frappe.whitelist()
	def move_table(self, table: str):
		self.check_permission("write")
		if self.docstatus != 0 or self.order_type != "Dine-in":
			frappe.throw(_("Only open dine-in orders can move tables."))
		self.table = table
		self.save()
		return self.table
