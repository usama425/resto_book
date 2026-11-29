# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""What is thrown away, why, and what it costs."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, flt, getdate, nowdate

from resto_book.utils import calculations as calc

GROUPS = ("Reason", "Ingredient or Dish", "Day")


def execute(filters=None):
	filters = frappe._dict(filters or {})
	group_by = filters.group_by if filters.group_by in GROUPS else "Reason"
	conditions = ["w.docstatus = 1", "w.posting_date between %(start)s and %(end)s"]
	values = {
		"start": getdate(filters.from_date or add_days(nowdate(), -30)),
		"end": getdate(filters.to_date or nowdate()),
	}
	if filters.outlet:
		conditions.append("w.outlet = %(outlet)s")
		values["outlet"] = filters.outlet
	rows = frappe.db.sql(
		f"""select w.reason, w.posting_date, i.item_type, i.ingredient, i.menu_item, i.qty, i.unit, i.cost
		from `tabWastage Entry Item` i join `tabWastage Entry` w on w.name = i.parent
		where {" and ".join(conditions)} and i.parenttype = 'Wastage Entry'""",
		values,
		as_dict=True,
	)
	groups = defaultdict(lambda: {"entries": 0, "qty": 0.0, "cost": 0.0, "unit": ""})
	for r in rows:
		if group_by == "Day":
			key = str(r.posting_date)
		elif group_by == "Ingredient or Dish":
			key = r.ingredient or r.menu_item
		else:
			key = r.reason
		g = groups[key]
		g["entries"] += 1
		g["cost"] += flt(r.cost)
		if group_by == "Ingredient or Dish":
			g["qty"] += flt(r.qty)
			g["unit"] = r.unit
	total = sum(g["cost"] for g in groups.values())
	data = [
		{"label": key, **g, "cost": calc.money(g["cost"]), "share": round(calc.pct(g["cost"], total), 1)}
		for key, g in sorted(
			groups.items(), key=lambda kv: str(kv[0]) if group_by == "Day" else -kv[1]["cost"]
		)
	]
	columns = [
		{
			"fieldname": "label",
			"label": _(group_by),
			"fieldtype": "Date" if group_by == "Day" else "Data",
			"width": 190,
		},
		{"fieldname": "entries", "label": _("Lines"), "fieldtype": "Int", "width": 70},
	]
	if group_by == "Ingredient or Dish":
		columns += [
			{"fieldname": "qty", "label": _("Qty"), "fieldtype": "Float", "precision": 3, "width": 90},
			{"fieldname": "unit", "label": _("Unit"), "fieldtype": "Data", "width": 80},
		]
	columns += [
		{"fieldname": "cost", "label": _("Cost"), "fieldtype": "Currency", "width": 130},
		{"fieldname": "share", "label": _("Share"), "fieldtype": "Percent", "width": 80},
	]
	chart = (
		{
			"data": {
				"labels": [str(d["label"]) for d in data[:15]],
				"datasets": [{"name": _("Cost"), "values": [d["cost"] for d in data[:15]]}],
			},
			"type": "line" if group_by == "Day" else "bar",
			"colors": ["#b91c1c"],
			"fieldtype": "Currency",
		}
		if data
		else None
	)
	return (
		columns,
		data,
		None,
		chart,
		[{"label": _("Wasted"), "value": calc.money(total), "datatype": "Currency", "indicator": "Red"}],
	)
