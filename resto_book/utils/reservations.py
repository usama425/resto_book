"""Table availability and assignment for reservations (staff and online)."""

from datetime import datetime, timedelta

import frappe
from frappe.utils import cint, get_datetime, getdate, now_datetime

from resto_book.utils import calculations as calc
from resto_book.utils.settings import get_settings

ACTIVE = ("Requested", "Confirmed", "Seated")


def service_windows(outlet: str, day) -> list[tuple[datetime, datetime]]:
	hours = frappe.get_all(
		"Restaurant Outlet Hours",
		filters={"parent": outlet, "parenttype": "Restaurant Outlet"},
		fields=["weekday", "opens_at", "closes_at"],
	)
	return calc.opening_windows(getdate(day), hours)


def bookable_tables(outlet: str, online: bool = False) -> list[dict]:
	filters = {"outlet": outlet, "is_active": 1, "status": ("!=", "Out of Service")}
	if online:
		filters["bookable_online"] = 1
	return frappe.get_all(
		"Dining Table", filters=filters, fields=["name", "seats", "min_party", "sort_order"]
	)


def busy_periods(outlet: str, start: datetime, end: datetime, exclude: str | None = None) -> list[dict]:
	"""Bookings and tables in use that could collide with start..end."""
	settings = get_settings()
	margin = timedelta(minutes=cint(settings.dining_minutes) + cint(settings.buffer_minutes) or 120)
	rows = frappe.get_all(
		"Table Reservation",
		filters={
			"outlet": outlet,
			"status": ("in", ACTIVE),
			"table": ("is", "set"),
			"name": ("!=", exclude or ""),
			"start_datetime": ("<", end + margin),
			"end_datetime": (">", start - margin),
		},
		fields=["table", "start_datetime", "end_datetime"],
	)
	periods = [
		{"table": r.table, "start": get_datetime(r.start_datetime), "end": get_datetime(r.end_datetime)}
		for r in rows
	]
	now = now_datetime()
	if start < now + timedelta(hours=3):
		# walk-ins sitting at a table right now keep it for a typical meal
		meal = timedelta(minutes=cint(settings.dining_minutes) or 90)
		for t in frappe.get_all(
			"Dining Table",
			filters={"outlet": outlet, "status": "Occupied"},
			fields=["name", "occupied_since"],
		):
			since = get_datetime(t.occupied_since) if t.occupied_since else now
			periods.append(
				{"table": t.name, "start": since, "end": max(since + meal, now + timedelta(minutes=15))}
			)
	return periods


def find_table(
	outlet: str, party_size: int, start: datetime, end: datetime, exclude=None, online=False
) -> str | None:
	settings = get_settings()
	return calc.pick_table(
		bookable_tables(outlet, online),
		party_size,
		start,
		end,
		busy_periods(outlet, start, end, exclude),
		settings.buffer_minutes,
	)


def table_conflict(table: str, start: datetime, end: datetime, exclude=None) -> bool:
	outlet = frappe.db.get_value("Dining Table", table, "outlet")
	settings = get_settings()
	return any(
		p["table"] == table and calc.overlaps(start, end, p["start"], p["end"], settings.buffer_minutes)
		for p in busy_periods(outlet, start, end, exclude)
	)


def available_slots(outlet: str, day, party_size: int, online: bool = True) -> list[dict]:
	"""Bookable start times on a service day: {"value": ISO datetime, "label": "HH:MM"}. Late slots of a
	service that runs past midnight fall on the next calendar date, so the full datetime is returned."""
	settings = get_settings()
	day = getdate(day)
	windows = service_windows(outlet, day)
	if not windows:
		return []
	earliest = now_datetime() + timedelta(minutes=cint(settings.min_notice_minutes))
	duration = cint(settings.dining_minutes) or 90
	start = windows[0][0]
	end = windows[-1][1]
	slots = calc.available_slots(
		windows,
		slot_minutes=cint(settings.slot_minutes) or 30,
		duration_minutes=duration,
		tables=bookable_tables(outlet, online),
		bookings=busy_periods(outlet, start, end),
		party_size=int(party_size),
		buffer_minutes=settings.buffer_minutes,
		earliest=earliest,
	)
	return [{"value": s.strftime("%Y-%m-%d %H:%M:%S"), "label": s.strftime("%H:%M")} for s in slots]
