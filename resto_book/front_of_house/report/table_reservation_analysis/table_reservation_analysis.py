# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Bookings, guests, no-shows and cancellations by day, weekday, hour, source or status."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, get_datetime, getdate, nowdate

from resto_book.utils import calculations as calc

GROUPS = ("Day", "Weekday", "Hour", "Source", "Occasion")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	group_by = filters.group_by if filters.group_by in GROUPS else "Day"
	start = getdate(filters.from_date or add_days(nowdate(), -30))
	end = getdate(filters.to_date or nowdate())
	conditions = {"reservation_date": ("between", [start, end])}
	if filters.outlet:
		conditions["outlet"] = filters.outlet
	bookings = frappe.get_list(
		"Table Reservation",
		filters=conditions,
		fields=["reservation_date", "start_datetime", "source", "status", "party_size", "occasion"],
		limit_page_length=0,
	)
	rows = defaultdict(lambda: defaultdict(int))
	for b in bookings:
		if group_by == "Weekday":
			key = calc.WEEKDAYS[getdate(b.reservation_date).weekday()]
		elif group_by == "Hour":
			key = f"{get_datetime(b.start_datetime).hour:02d}:00" if b.start_datetime else _("Unknown")
		elif group_by == "Source":
			key = b.source or _("Not set")
		elif group_by == "Occasion":
			key = b.occasion or _("None")
		else:
			key = str(b.reservation_date)
		r = rows[key]
		r["bookings"] += 1
		r["guests"] += cint(b.party_size)
		r["honoured"] += int(b.status in ("Seated", "Completed"))
		r["no_shows"] += int(b.status == "No Show")
		r["cancelled"] += int(b.status == "Cancelled")
		r["pending"] += int(b.status in ("Requested", "Confirmed"))
	order = (lambda k: calc.WEEKDAYS.index(k) if k in calc.WEEKDAYS else 99) if group_by == "Weekday" else str
	data = []
	for key in sorted(rows, key=order):
		r = rows[key]
		decided = r["honoured"] + r["no_shows"]
		data.append(
			{
				"label": key,
				**r,
				"no_show_rate": round(calc.pct(r["no_shows"], decided), 1),
				"average_party": round(r["guests"] / r["bookings"], 1) if r["bookings"] else 0,
			}
		)
	total = sum(r["bookings"] for r in data)
	no_shows = sum(r["no_shows"] for r in data)
	honoured = sum(r["honoured"] for r in data)
	summary = [
		{"label": _("Bookings"), "value": total, "datatype": "Int"},
		{"label": _("Guests Booked"), "value": sum(r["guests"] for r in data), "datatype": "Int"},
		{
			"label": _("No-Show Rate"),
			"value": round(calc.pct(no_shows, honoured + no_shows), 1),
			"datatype": "Percent",
			"indicator": "Red" if calc.pct(no_shows, honoured + no_shows) > 10 else "Green",
		},
		{"label": _("Cancelled"), "value": sum(r["cancelled"] for r in data), "datatype": "Int"},
	]
	chart = (
		{
			"data": {
				"labels": [str(r["label"]) for r in data],
				"datasets": [
					{"name": _("Honoured"), "values": [r["honoured"] for r in data]},
					{"name": _("No-shows"), "values": [r["no_shows"] for r in data]},
					{"name": _("Cancelled"), "values": [r["cancelled"] for r in data]},
				],
			},
			"type": "bar",
			"barOptions": {"stacked": 1},
			"colors": ["#16a34a", "#7c3aed", "#ef4444"],
		}
		if data
		else None
	)
	return columns(group_by), data, None, chart, summary


def columns(group_by):
	return [
		{
			"fieldname": "label",
			"label": _(group_by),
			"fieldtype": "Date" if group_by == "Day" else "Data",
			"width": 130,
		},
		{"fieldname": "bookings", "label": _("Bookings"), "fieldtype": "Int", "width": 90},
		{"fieldname": "guests", "label": _("Guests"), "fieldtype": "Int", "width": 80},
		{
			"fieldname": "average_party",
			"label": _("Average Party"),
			"fieldtype": "Float",
			"precision": 1,
			"width": 110,
		},
		{"fieldname": "honoured", "label": _("Seated"), "fieldtype": "Int", "width": 80},
		{"fieldname": "no_shows", "label": _("No-Shows"), "fieldtype": "Int", "width": 90},
		{"fieldname": "no_show_rate", "label": _("No-Show Rate"), "fieldtype": "Percent", "width": 110},
		{"fieldname": "cancelled", "label": _("Cancelled"), "fieldtype": "Int", "width": 90},
		{"fieldname": "pending", "label": _("Still Upcoming"), "fieldtype": "Int", "width": 110},
	]
