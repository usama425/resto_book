import frappe
from frappe import _
from frappe.utils import add_days, cint, nowdate

from resto_book.utils.settings import get_settings

no_cache = 1


def get_context(context):
	settings = get_settings()
	context.title = _("Book a Table")
	context.enabled = cint(settings.allow_online_reservations)
	context.outlets = frappe.get_all(
		"Restaurant Outlet",
		filters={"is_active": 1, "accepts_online_reservations": 1},
		fields=["name", "address", "phone"],
		order_by="name",
	)
	context.max_party = cint(settings.max_online_party_size) or 8
	context.min_date = nowdate()
	context.max_date = str(add_days(nowdate(), cint(settings.max_days_ahead) or 30))
	context.terms = settings.reservation_terms
	return context
