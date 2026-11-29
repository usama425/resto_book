"""Order helpers: business day, daily numbers, tables and the closed-day lock."""

import frappe
from frappe import _
from frappe.utils import get_datetime, get_time, now_datetime

from resto_book.utils import calculations as calc
from resto_book.utils.notify import broadcast

OPEN_STATUSES = ("Open", "In Kitchen", "Ready", "Served")


def business_date_for(outlet: str, moment=None):
	cutoff = frappe.get_cached_value("Restaurant Outlet", outlet, "business_day_cutoff") if outlet else None
	return calc.business_date(get_datetime(moment or now_datetime()), get_time(cutoff) if cutoff else None)


def next_number(doctype: str, field: str, outlet: str, business_date) -> int:
	last = frappe.db.sql(
		f"select max(`{field}`) from `tab{doctype}` where outlet = %s and business_date = %s",
		(outlet, business_date),
	)[0][0]
	return int(last or 0) + 1


def day_closed(outlet: str, business_date) -> str | None:
	return frappe.db.get_value(
		"Day Closing", {"outlet": outlet, "business_date": business_date, "docstatus": 1}, "name"
	)


def assert_day_open(outlet: str, business_date):
	closing = day_closed(outlet, business_date)
	if closing:
		frappe.throw(
			_("The business day {0} at {1} is already closed ({2}).").format(
				frappe.format(business_date, "Date"), outlet, closing
			),
			title=_("Day Closed"),
		)


def table_label(table: str | None) -> str:
	return frappe.get_cached_value("Dining Table", table, "table_number") if table else ""


def open_order_on_table(table: str, exclude: str | None = None) -> str | None:
	return frappe.db.get_value(
		"Restaurant Order",
		{"table": table, "docstatus": 0, "status": ("in", OPEN_STATUSES), "name": ("!=", exclude or "")},
		"name",
	)


def set_table_status(table: str | None, status: str, order: str | None = None):
	if not table:
		return
	values = {"status": status}
	if status == "Occupied":
		values.update({"current_order": order, "occupied_since": now_datetime()})
	elif status in ("Available", "Needs Cleaning", "Out of Service"):
		values.update({"current_order": None, "occupied_since": None})
	frappe.db.set_value("Dining Table", table, values, update_modified=False)
	broadcast("resto_table_update", {"table": table, "status": status, "order": order})


def release_table(table: str | None, order: str, status: str = "Needs Cleaning"):
	"""Free a table if this order is the one sitting on it."""
	if table and frappe.db.get_value("Dining Table", table, "current_order") == order:
		set_table_status(table, status)
