# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Sales by day, weekday, hour, order type, channel, server, table or payment method."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, nowdate

from resto_book.utils import calculations as calc

GROUPS = ("Day", "Weekday", "Hour", "Order Type", "Channel", "Server", "Table", "Payment Method")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	group_by = filters.group_by if filters.group_by in GROUPS else "Day"
	start = getdate(filters.from_date or add_days(nowdate(), -30))
	end = getdate(filters.to_date or nowdate())
	conditions = {"docstatus": 1, "business_date": ("between", [start, end])}
	if filters.outlet:
		conditions["outlet"] = filters.outlet
	orders = frappe.get_list(
		"Restaurant Order",
		filters=conditions,
		fields=[
			"name",
			"business_date",
			"opened_on",
			"order_type",
			"order_channel",
			"waiter",
			"table",
			"covers",
			"items_total",
			"discount_amount",
			"service_charge",
			"tax_amount",
			"rounding_adjustment",
			"grand_total",
		],
		limit_page_length=0,
	)
	if group_by == "Payment Method":
		return payment_view(orders)
	rows = defaultdict(lambda: defaultdict(float))
	for o in orders:
		key = label_for(o, group_by)
		r = rows[key]
		r["bills"] += 1
		r["guests"] += cint(o.covers)
		r["gross"] += flt(o.items_total)
		r["discounts"] += flt(o.discount_amount)
		r["service"] += flt(o.service_charge)
		r["tax"] += flt(o.tax_amount)
		r["billed"] += flt(o.grand_total)
		r["net"] += flt(o.grand_total) - flt(o.tax_amount) - flt(o.rounding_adjustment)
	data = []
	for key in sorted(rows, key=sort_key(group_by)):
		r = rows[key]
		data.append(
			{
				"label": key,
				**{k: calc.money(v) if k not in ("bills", "guests") else int(v) for k, v in r.items()},
				"average_bill": calc.money(r["billed"] / r["bills"]) if r["bills"] else 0,
				"per_guest": calc.money(r["net"] / r["guests"]) if r["guests"] else 0,
			}
		)
	total_net = sum(r["net"] for r in data)
	for r in data:
		r["share"] = round(calc.pct(r["net"], total_net), 2)
	return columns(group_by), data, None, chart(data, group_by), summary(data)


def label_for(order, group_by):
	if group_by == "Weekday":
		return calc.WEEKDAYS[getdate(order.business_date).weekday()]
	if group_by == "Hour":
		return f"{get_datetime(order.opened_on).hour:02d}:00" if order.opened_on else _("Unknown")
	if group_by == "Order Type":
		return order.order_type
	if group_by == "Channel":
		return order.order_channel or _("Not set")
	if group_by == "Server":
		if not order.waiter:
			return _("Not set")
		return frappe.get_cached_value("User", order.waiter, "full_name") or order.waiter
	if group_by == "Table":
		return (
			frappe.get_cached_value("Dining Table", order.table, "table_number")
			if order.table
			else _("No table")
		)
	return str(order.business_date)


def sort_key(group_by):
	if group_by == "Weekday":
		return lambda k: calc.WEEKDAYS.index(k) if k in calc.WEEKDAYS else 99
	return lambda k: str(k)


def payment_view(orders):
	names = [o.name for o in orders] or [""]
	rows = frappe.db.sql(
		"""select payment_method as label, count(*) as transactions, sum(amount) as amount, sum(change_given) as change_given
		from `tabRestaurant Order Payment` where parenttype = 'Restaurant Order' and parent in %(names)s
		group by payment_method order by amount desc""",
		{"names": tuple(names)},
		as_dict=True,
	)
	total = sum(flt(r.amount) for r in rows)
	for r in rows:
		r["share"] = round(calc.pct(r.amount, total), 2)
	columns = [
		{
			"fieldname": "label",
			"label": _("Payment Method"),
			"fieldtype": "Link",
			"options": "Restaurant Payment Method",
			"width": 180,
		},
		{"fieldname": "transactions", "label": _("Payments"), "fieldtype": "Int", "width": 100},
		{"fieldname": "amount", "label": _("Amount"), "fieldtype": "Currency", "width": 140},
		{"fieldname": "change_given", "label": _("Change Given"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "share", "label": _("Share"), "fieldtype": "Percent", "width": 90},
	]
	chart = (
		{
			"data": {
				"labels": [r.label for r in rows],
				"datasets": [{"name": _("Amount"), "values": [flt(r.amount) for r in rows]}],
			},
			"type": "donut",
		}
		if rows
		else None
	)
	return columns, rows, None, chart, [{"label": _("Taken"), "value": total, "datatype": "Currency"}]


def columns(group_by):
	currency = {"fieldtype": "Currency", "width": 120}
	label_type = {"Day": ("Date", None), "Table": ("Data", None), "Channel": ("Data", None)}
	fieldtype, options = label_type.get(group_by, ("Data", None))
	return [
		{
			"fieldname": "label",
			"label": _(group_by),
			"fieldtype": fieldtype,
			"options": options,
			"width": 140,
		},
		{"fieldname": "bills", "label": _("Bills"), "fieldtype": "Int", "width": 70},
		{"fieldname": "guests", "label": _("Guests"), "fieldtype": "Int", "width": 75},
		{"fieldname": "gross", "label": _("Items Sold"), **currency},
		{"fieldname": "discounts", "label": _("Discounts"), **currency},
		{"fieldname": "service", "label": _("Service Charge"), **currency},
		{"fieldname": "tax", "label": _("Tax"), **currency},
		{"fieldname": "net", "label": _("Net Sales"), **currency},
		{"fieldname": "billed", "label": _("Total Billed"), **currency},
		{"fieldname": "average_bill", "label": _("Average Bill"), **currency},
		{"fieldname": "per_guest", "label": _("Net per Guest"), **currency},
		{"fieldname": "share", "label": _("Share"), "fieldtype": "Percent", "width": 80},
	]


def chart(data, group_by):
	if not data:
		return None
	return {
		"data": {
			"labels": [str(r["label"]) for r in data],
			"datasets": [{"name": _("Net Sales"), "values": [r["net"] for r in data]}],
		},
		"type": "line" if group_by in ("Day", "Hour") else "bar",
		"colors": ["#16a34a"],
		"fieldtype": "Currency",
	}


def summary(data):
	bills = sum(r["bills"] for r in data)
	guests = sum(r["guests"] for r in data)
	net = sum(r["net"] for r in data)
	billed = sum(r["billed"] for r in data)
	return [
		{"label": _("Net Sales"), "value": net, "datatype": "Currency", "indicator": "Green"},
		{"label": _("Bills"), "value": bills, "datatype": "Int"},
		{"label": _("Guests"), "value": guests, "datatype": "Int"},
		{"label": _("Average Bill"), "value": billed / bills if bills else 0, "datatype": "Currency"},
		{
			"label": _("Discounts"),
			"value": sum(r["discounts"] for r in data),
			"datatype": "Currency",
			"indicator": "Orange",
		},
	]
