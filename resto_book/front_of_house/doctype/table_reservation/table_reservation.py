# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, get_datetime, get_url, getdate, now_datetime

from resto_book.utils import calculations as calc
from resto_book.utils.notify import broadcast, send_email
from resto_book.utils.orders import open_order_on_table, set_table_status, table_label
from resto_book.utils.reservations import find_table, table_conflict
from resto_book.utils.settings import get_settings, require_outlet

COLORS = {
	"Requested": "#f59e0b",
	"Confirmed": "#2563eb",
	"Seated": "#16a34a",
	"Completed": "#64748b",
	"Cancelled": "#ef4444",
	"No Show": "#7c3aed",
}


class TableReservation(Document):
	def before_insert(self):
		require_outlet(self)
		self.manage_token = frappe.generate_hash(length=24)
		if self.source != "Online" and self.status == "Requested":
			self.status = "Confirmed"

	def validate(self):
		settings = get_settings()
		if cint(self.party_size) < 1:
			frappe.throw(_("The party needs at least one guest."))
		self.duration_minutes = cint(self.duration_minutes) or cint(settings.dining_minutes) or 90
		self.start_datetime = get_datetime(f"{self.reservation_date} {self.reservation_time}")
		self.end_datetime = self.start_datetime + timedelta(minutes=self.duration_minutes)
		self.color = COLORS.get(self.status, "#64748b")
		if self.status not in ("Requested", "Confirmed"):
			return
		if (
			self.is_new()
			and self.source != "Walk-in"
			and self.start_datetime < now_datetime() - timedelta(minutes=15)
		):
			frappe.throw(_("The booking time has already passed."))
		if self.is_new() or self.has_changed_booking():
			self.assign_table()

	def has_changed_booking(self) -> bool:
		return any(
			self.has_value_changed(f)
			for f in (
				"reservation_date",
				"reservation_time",
				"duration_minutes",
				"party_size",
				"table",
				"status",
			)
		)

	def assign_table(self):
		if self.table:
			table = frappe.db.get_value(
				"Dining Table", self.table, ["outlet", "seats", "min_party", "is_active"], as_dict=True
			)
			if not table or table.outlet != self.outlet or not table.is_active:
				frappe.throw(
					_("Table {0} is not an active table of {1}.").format(table_label(self.table), self.outlet)
				)
			if cint(table.seats) < cint(self.party_size):
				frappe.msgprint(
					_("Table {0} seats {1}, the party is {2}.").format(
						table_label(self.table), table.seats, self.party_size
					),
					indicator="orange",
					alert=True,
				)
			if table_conflict(self.table, self.start_datetime, self.end_datetime, exclude=self.name):
				frappe.throw(
					_("Table {0} is already booked around {1}.").format(
						table_label(self.table), self.start_datetime.strftime("%H:%M")
					),
					title=_("Table Not Free"),
				)
			return
		self.table = find_table(
			self.outlet,
			cint(self.party_size),
			self.start_datetime,
			self.end_datetime,
			exclude=self.name,
			online=self.source == "Online",
		)
		if not self.table:
			if self.status == "Confirmed":
				frappe.throw(
					_("No table for {0} is free at {1}. Try another time or pick a table.").format(
						self.party_size, self.start_datetime.strftime("%H:%M")
					),
					title=_("Fully Booked"),
				)
			frappe.msgprint(
				_("No table is free at that time yet; the booking stays as a request."), alert=True
			)

	def after_insert(self):
		if self.status == "Confirmed":
			self.send_confirmation()
		broadcast("resto_reservation_update", {"reservation": self.name, "outlet": self.outlet})

	def on_update(self):
		before = self.get_doc_before_save()
		if before and before.status == "Requested" and self.status == "Confirmed":
			self.send_confirmation()
		if before:
			broadcast("resto_reservation_update", {"reservation": self.name, "outlet": self.outlet})

	def send_confirmation(self):
		if not self.email or cint(self.confirmation_sent):
			return
		sent = send_email(
			[self.email],
			_("Your table at {0} is booked").format(self.outlet),
			"reservation_confirmation",
			{
				"guest_name": self.guest_name,
				"outlet": self.outlet,
				"when": frappe.format(self.start_datetime, "Datetime"),
				"party_size": self.party_size,
				"reference": self.name,
				"manage_url": get_url(f"/reservation?token={self.manage_token}"),
			},
			(self.doctype, self.name),
		)
		if sent:
			self.db_set("confirmation_sent", 1, update_modified=False)

	def set_status(self, status: str):
		if not calc.can_transition(calc.RESERVATION_FLOW, self.status, status):
			frappe.throw(_("A booking cannot go from {0} to {1}.").format(_(self.status), _(status)))
		self.status = status
		self.save()

	# ------------------------------------------------------------ actions
	@frappe.whitelist()
	def confirm(self):
		self.check_permission("write")
		self.set_status("Confirmed")
		return self.status

	@frappe.whitelist()
	def seat(self):
		"""Seat the party: open a dine-in order on the table."""
		self.check_permission("write")
		if self.status not in ("Confirmed", "No Show"):
			frappe.throw(_("Only confirmed bookings can be seated."))
		if not self.table:
			frappe.throw(_("Choose a table first."))
		other = open_order_on_table(self.table)
		if other:
			frappe.throw(
				_("Table {0} is still occupied by order {1}.").format(table_label(self.table), other)
			)
		order = frappe.get_doc(
			{
				"doctype": "Restaurant Order",
				"outlet": self.outlet,
				"order_type": "Dine-in",
				"table": self.table,
				"covers": self.party_size,
				"customer_name": self.guest_name,
				"customer_phone": self.phone,
				"reservation": self.name,
				"notes": self.special_requests,
			}
		).insert()
		self.restaurant_order = order.name
		self.seated_at = now_datetime()
		self.set_status("Seated")
		set_table_status(self.table, "Occupied", order.name)
		return order.name

	@frappe.whitelist()
	def cancel_booking(self, reason: str | None = None):
		self.check_permission("write")
		self.cancellation_reason = reason or self.cancellation_reason
		self.set_status("Cancelled")
		return self.status

	@frappe.whitelist()
	def mark_no_show(self):
		self.check_permission("write")
		self.set_status("No Show")
		return self.status


def mark_no_shows():
	"""Scheduler: confirmed bookings whose guests never arrived become No Show."""
	settings = get_settings()
	limit = now_datetime() - timedelta(minutes=cint(settings.no_show_after_minutes) or 20)
	for name in frappe.get_all(
		"Table Reservation",
		filters={
			"status": "Confirmed",
			"start_datetime": ("<", limit),
			"reservation_date": (">=", getdate(limit) - timedelta(days=1)),
		},
		pluck="name",
	):
		try:
			doc = frappe.get_doc("Table Reservation", name)
			doc.set_status("No Show")
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"RestoBook: no-show update failed for {name}")
