# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Every day closing: sales, cash expected against counted, and the over / short."""

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate


def execute(filters=None):
	filters = frappe._dict(filters or {})
	conditions = {
		"docstatus": 1,
		"business_date": (
			"between",
			[getdate(filters.from_date or add_days(nowdate(), -30)), getdate(filters.to_date or nowdate())],
		),
	}
	if filters.outlet:
		conditions["outlet"] = filters.outlet
	fields = [
		"name",
		"outlet",
		"business_date",
		"orders_count",
		"covers",
		"net_sales",
		"tips",
		"discounts",
		"cancelled_orders",
		"cash_sales",
		"total_payouts",
		"expected_cash",
		"counted_cash",
		"over_short",
		"cashier",
	]
	has_je = frappe.get_meta("Day Closing").has_field("journal_entry")
	if has_je:
		fields.append("journal_entry")
	data = frappe.get_list(
		"Day Closing", filters=conditions, fields=fields, order_by="business_date desc", limit_page_length=0
	)
	currency = {"fieldtype": "Currency", "width": 120}
	columns = [
		{
			"fieldname": "name",
			"label": _("Day Closing"),
			"fieldtype": "Link",
			"options": "Day Closing",
			"width": 140,
		},
		{
			"fieldname": "outlet",
			"label": _("Outlet"),
			"fieldtype": "Link",
			"options": "Restaurant Outlet",
			"width": 140,
		},
		{"fieldname": "business_date", "label": _("Business Day"), "fieldtype": "Date", "width": 110},
		{"fieldname": "orders_count", "label": _("Bills"), "fieldtype": "Int", "width": 70},
		{"fieldname": "covers", "label": _("Guests"), "fieldtype": "Int", "width": 75},
		{"fieldname": "net_sales", "label": _("Net Sales"), **currency},
		{"fieldname": "discounts", "label": _("Discounts"), **currency},
		{"fieldname": "tips", "label": _("Tips"), **currency},
		{"fieldname": "cancelled_orders", "label": _("Voids / Refunds"), "fieldtype": "Int", "width": 110},
		{"fieldname": "cash_sales", "label": _("Cash Taken"), **currency},
		{"fieldname": "total_payouts", "label": _("Paid Out"), **currency},
		{"fieldname": "expected_cash", "label": _("Expected Cash"), **currency},
		{"fieldname": "counted_cash", "label": _("Counted Cash"), **currency},
		{"fieldname": "over_short", "label": _("Over / Short"), **currency},
		{
			"fieldname": "cashier",
			"label": _("Closed By"),
			"fieldtype": "Link",
			"options": "User",
			"width": 150,
		},
	]
	if has_je:
		columns.append(
			{
				"fieldname": "journal_entry",
				"label": _("Journal Entry"),
				"fieldtype": "Link",
				"options": "Journal Entry",
				"width": 140,
			}
		)
	over_short = sum(flt(r.over_short) for r in data)
	summary = [
		{"label": _("Days"), "value": len(data), "datatype": "Int"},
		{"label": _("Net Sales"), "value": sum(flt(r.net_sales) for r in data), "datatype": "Currency"},
		{
			"label": _("Cash Over / Short"),
			"value": over_short,
			"datatype": "Currency",
			"indicator": "Red" if over_short < 0 else "Green",
		},
		{"label": _("Days Short"), "value": sum(1 for r in data if flt(r.over_short) < 0), "datatype": "Int"},
	]
	return columns, data, None, None, summary
