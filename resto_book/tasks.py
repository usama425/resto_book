"""Scheduled jobs. Each record is processed and committed on its own, so one failure never stops the rest."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_days, get_url, now_datetime, nowdate

from resto_book.utils.notify import send_email
from resto_book.utils.recipes import refresh_recipe_costs


def mark_no_shows():
	from resto_book.front_of_house.doctype.table_reservation.table_reservation import mark_no_shows as run

	run()


def refresh_costs():
	"""Ingredient prices move with every delivery: keep recipe costs and dish margins current."""
	names = frappe.get_all("Recipe", filters={"is_active": 1}, pluck="name")
	if names:
		refresh_recipe_costs(names)
		frappe.db.commit()


def send_reservation_reminders():
	"""Email guests booked for tomorrow (when an outgoing email account exists)."""
	tomorrow = add_days(nowdate(), 1)
	for r in frappe.get_all(
		"Table Reservation",
		filters={"reservation_date": tomorrow, "status": "Confirmed", "email": ("is", "set")},
		fields=["name", "guest_name", "email", "outlet", "start_datetime", "party_size", "manage_token"],
	):
		try:
			send_email(
				[r.email],
				_("See you tomorrow at {0}").format(r.outlet),
				"reservation_reminder",
				{
					"guest_name": r.guest_name,
					"outlet": r.outlet,
					"when": frappe.format(r.start_datetime, "Datetime"),
					"party_size": r.party_size,
					"manage_url": get_url(f"/reservation?token={r.manage_token}"),
				},
				("Table Reservation", r.name),
			)
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"RestoBook: reminder failed for {r.name}")


def close_stale_tickets():
	"""Tickets left on the screens long after service (orders voided offline, test tickets) are closed."""
	limit = now_datetime() - timedelta(hours=8)
	for name in frappe.get_all(
		"Kitchen Order",
		filters={"status": ("in", ("Queued", "In Progress", "Ready")), "fired_on": ("<", limit)},
		pluck="name",
	):
		try:
			kot = frappe.get_doc("Kitchen Order", name)
			kot.status = "Served" if kot.status == "Ready" else "Cancelled"
			kot.served_on = now_datetime() if kot.status == "Served" else None
			kot.flags.auto_closed = True
			kot.flags.ignore_permissions = True
			kot.save()
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"RestoBook: could not close ticket {name}")


def remind_day_closing():
	"""If yesterday's business day has paid orders but no closing, tell the managers."""
	from resto_book.utils.notify import notify, users_with_role

	yesterday = add_days(nowdate(), -1)
	for outlet in frappe.get_all("Restaurant Outlet", filters={"is_active": 1}, pluck="name"):
		if frappe.db.exists(
			"Day Closing", {"outlet": outlet, "business_date": yesterday, "docstatus": ("<", 2)}
		):
			continue
		if not frappe.db.exists(
			"Restaurant Order", {"outlet": outlet, "business_date": yesterday, "docstatus": 1}
		):
			continue
		notify(
			users_with_role("Restaurant Manager"),
			_("{0}: the business day {1} has not been closed yet").format(
				outlet, frappe.format(yesterday, "Date")
			),
			doctype="Restaurant Outlet",
			name=outlet,
		)
	frappe.db.commit()
