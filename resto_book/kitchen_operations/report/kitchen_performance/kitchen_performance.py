# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Ticket times by station, day or hour: how fast the kitchen works and how often it runs late."""

from collections import defaultdict
from statistics import median

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, nowdate

from resto_book.utils import calculations as calc
from resto_book.utils.settings import get_settings

GROUPS = ("Station", "Day", "Hour")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	group_by = filters.group_by if filters.group_by in GROUPS else "Station"
	conditions = {
		"kot_type": "New",
		"status": ("!=", "Cancelled"),
		"business_date": (
			"between",
			[getdate(filters.from_date or add_days(nowdate(), -7)), getdate(filters.to_date or nowdate())],
		),
	}
	if filters.outlet:
		conditions["outlet"] = filters.outlet
	if filters.station:
		conditions["kitchen_station"] = filters.station
	tickets = frappe.get_list(
		"Kitchen Order",
		filters=conditions,
		fields=[
			"name",
			"kitchen_station",
			"business_date",
			"fired_on",
			"ready_on",
			"prep_minutes",
			"is_late",
		],
		limit_page_length=0,
	)
	items = defaultdict(float)
	if tickets:
		for parent, qty in frappe.db.sql(
			"""select parent, sum(qty) from `tabKitchen Order Item`
			where parenttype = 'Kitchen Order' and parent in %(names)s group by parent""",
			{"names": tuple(t.name for t in tickets)},
		):
			items[parent] = flt(qty)
	late_limit = cint(get_settings().late_after_minutes) or 15
	groups = defaultdict(list)
	for t in tickets:
		if group_by == "Day":
			key = str(t.business_date)
		elif group_by == "Hour":
			key = f"{get_datetime(t.fired_on).hour:02d}:00" if t.fired_on else _("Unknown")
		else:
			key = t.kitchen_station or _("Kitchen")
		groups[key].append(t)
	data = []
	for key in sorted(groups):
		group = groups[key]
		timed = [flt(t.prep_minutes) for t in group if t.ready_on]
		data.append(
			{
				"label": key,
				"tickets": len(group),
				"dishes": sum(items[t.name] for t in group),
				"bumped": len(timed),
				"average_minutes": round(sum(timed) / len(timed), 1) if timed else None,
				"median_minutes": round(median(timed), 1) if timed else None,
				"slowest_minutes": round(max(timed), 1) if timed else None,
				"late": sum(1 for t in group if t.ready_on and cint(t.is_late)),
				"late_percent": round(
					calc.pct(sum(1 for t in group if t.ready_on and cint(t.is_late)), len(timed)), 1
				)
				if timed
				else 0,
			}
		)
	timed_all = [flt(t.prep_minutes) for t in tickets if t.ready_on]
	summary = [
		{"label": _("Tickets"), "value": len(tickets), "datatype": "Int"},
		{
			"label": _("Average Ticket Time"),
			"value": round(sum(timed_all) / len(timed_all), 1) if timed_all else 0,
			"datatype": "Float",
		},
		{
			"label": _("Late (over {0} min)").format(late_limit),
			"value": round(
				calc.pct(sum(1 for t in tickets if t.ready_on and cint(t.is_late)), len(timed_all)), 1
			)
			if timed_all
			else 0,
			"datatype": "Percent",
			"indicator": "Red",
		},
		{
			"label": _("Never Bumped"),
			"value": len(tickets) - len(timed_all),
			"datatype": "Int",
			"indicator": "Orange",
		},
	]
	chart = (
		{
			"data": {
				"labels": [r["label"] for r in data],
				"datasets": [
					{"name": _("Average minutes"), "values": [r["average_minutes"] or 0 for r in data]}
				],
			},
			"type": "line" if group_by in ("Day", "Hour") else "bar",
			"colors": ["#ef4444"],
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
			"width": 140,
		},
		{"fieldname": "tickets", "label": _("Tickets"), "fieldtype": "Int", "width": 80},
		{"fieldname": "dishes", "label": _("Dishes"), "fieldtype": "Float", "precision": 0, "width": 80},
		{"fieldname": "bumped", "label": _("Bumped"), "fieldtype": "Int", "width": 80},
		{
			"fieldname": "average_minutes",
			"label": _("Average (min)"),
			"fieldtype": "Float",
			"precision": 1,
			"width": 110,
		},
		{
			"fieldname": "median_minutes",
			"label": _("Median (min)"),
			"fieldtype": "Float",
			"precision": 1,
			"width": 110,
		},
		{
			"fieldname": "slowest_minutes",
			"label": _("Slowest (min)"),
			"fieldtype": "Float",
			"precision": 1,
			"width": 110,
		},
		{"fieldname": "late", "label": _("Late"), "fieldtype": "Int", "width": 70},
		{"fieldname": "late_percent", "label": _("Late %"), "fieldtype": "Percent", "width": 80},
	]
