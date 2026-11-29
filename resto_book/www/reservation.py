import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime

no_cache = 1


def get_context(context):
	context.title = _("Your Booking")
	token = frappe.form_dict.get("token") or ""
	context.token = token
	context.booking = None
	if len(token) >= 20:
		booking = frappe.db.get_value(
			"Table Reservation",
			{"manage_token": token},
			["name", "outlet", "guest_name", "party_size", "start_datetime", "status"],
			as_dict=True,
		)
		if booking:
			booking.when = frappe.format(booking.start_datetime, "Datetime")
			booking.can_cancel = (
				booking.status in ("Requested", "Confirmed")
				and get_datetime(booking.start_datetime) > now_datetime()
			)
			booking.reference = booking.name
			context.booking = booking
	return context
