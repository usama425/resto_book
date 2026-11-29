# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Theoretical against actual food cost.

Theoretical usage is what the recipes say the dishes sold should have used. Actual usage adds what was wasted
and what stock counts found missing (or extra). The gap between them is shrinkage: over-portioning,
unrecorded waste or theft.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from resto_book.utils import calculations as calc

GROUPS = ("Ingredient Group", "Ingredient")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	group_by = filters.group_by if filters.group_by in GROUPS else "Ingredient Group"
	start = getdate(filters.from_date or add_days(nowdate(), -30))
	end = getdate(filters.to_date or nowdate())
	conditions = ["l.is_cancelled = 0", "l.posting_date between %(start)s and %(end)s"]
	values = {"start": start, "end": end}
	if filters.outlet:
		conditions.append("l.outlet = %(outlet)s")
		values["outlet"] = filters.outlet
	rows = frappe.db.sql(
		f"""select l.ingredient, i.ingredient_group, l.reason, sum(l.value_change) as value
		from `tabIngredient Ledger Entry` l join `tabIngredient` i on i.name = l.ingredient
		where {" and ".join(conditions)}
		group by l.ingredient, i.ingredient_group, l.reason""",
		values,
		as_dict=True,
	)
	totals = defaultdict(lambda: defaultdict(float))
	for r in rows:
		key = r.ingredient if group_by == "Ingredient" else (r.ingredient_group or _("Other"))
		totals[key][r.reason] += flt(r.value)
	data = []
	for key in sorted(totals):
		t = totals[key]
		theoretical = -t["Sale"]
		wastage = -t["Wastage"]
		count_variance = t["Stock Count"]  # negative: stock went missing
		actual = theoretical + wastage - count_variance
		data.append(
			{
				"label": key,
				"purchases": calc.money(t["Purchase"]),
				"theoretical": calc.money(theoretical),
				"wastage": calc.money(wastage),
				"count_variance": calc.money(count_variance),
				"actual": calc.money(actual),
				"variance": calc.money(actual - theoretical),
				"variance_percent": round(calc.pct(actual - theoretical, theoretical), 1)
				if theoretical
				else 0,
			}
		)
	sales_conditions = {"docstatus": 1, "business_date": ("between", [start, end])}
	if filters.outlet:
		sales_conditions["outlet"] = filters.outlet
	net_sales = sum(
		flt(o.grand_total) - flt(o.tax_amount) - flt(o.rounding_adjustment)
		for o in frappe.get_all(
			"Restaurant Order",
			filters=sales_conditions,
			fields=["grand_total", "tax_amount", "rounding_adjustment"],
		)
	)
	theoretical = sum(r["theoretical"] for r in data)
	actual = sum(r["actual"] for r in data)
	summary = [
		{"label": _("Net Sales"), "value": net_sales, "datatype": "Currency"},
		{
			"label": _("Theoretical Food Cost %"),
			"value": round(calc.pct(theoretical, net_sales), 1),
			"datatype": "Percent",
			"indicator": "Blue",
		},
		{
			"label": _("Actual Food Cost %"),
			"value": round(calc.pct(actual, net_sales), 1),
			"datatype": "Percent",
			"indicator": "Red" if actual > theoretical * 1.03 else "Green",
		},
		{
			"label": _("Shrinkage and Waste"),
			"value": calc.money(actual - theoretical),
			"datatype": "Currency",
			"indicator": "Orange",
		},
	]
	chart = (
		{
			"data": {
				"labels": [r["label"] for r in data],
				"datasets": [
					{"name": _("Theoretical"), "values": [r["theoretical"] for r in data]},
					{"name": _("Actual"), "values": [r["actual"] for r in data]},
				],
			},
			"type": "bar",
			"colors": ["#2563eb", "#ef4444"],
			"fieldtype": "Currency",
		}
		if data
		else None
	)
	return columns(group_by), data, None, chart, summary


def columns(group_by):
	currency = {"fieldtype": "Currency", "width": 125}
	label = {"fieldname": "label", "label": _(group_by), "width": 170}
	label.update(
		{"fieldtype": "Link", "options": "Ingredient"} if group_by == "Ingredient" else {"fieldtype": "Data"}
	)
	return [
		label,
		{"fieldname": "purchases", "label": _("Purchased"), **currency},
		{"fieldname": "theoretical", "label": _("Theoretical Usage"), **currency},
		{"fieldname": "wastage", "label": _("Recorded Waste"), **currency},
		{"fieldname": "count_variance", "label": _("Count Adjustments"), **currency},
		{"fieldname": "actual", "label": _("Actual Usage"), **currency},
		{"fieldname": "variance", "label": _("Above Theoretical"), **currency},
		{"fieldname": "variance_percent", "label": _("Variance %"), "fieldtype": "Percent", "width": 95},
	]
