# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""What is on the shelf: quantity, value and reorder status per ingredient (and outlet)."""

import frappe
from frappe import _
from frappe.utils import flt

from resto_book.utils import calculations as calc


def execute(filters=None):
	filters = frappe._dict(filters or {})
	conditions = ["i.is_active = 1"]
	values = {}
	if filters.ingredient_group:
		conditions.append("i.ingredient_group = %(group)s")
		values["group"] = filters.ingredient_group
	if filters.outlet:
		join = "left join `tabIngredient Stock` s on s.ingredient = i.name and s.outlet = %(outlet)s"
		values["outlet"] = filters.outlet
	else:
		join = "left join `tabIngredient Stock` s on s.ingredient = i.name"
	rows = frappe.db.sql(
		f"""select i.name as ingredient, i.ingredient_group, i.stock_unit, i.reorder_level, i.reorder_qty,
			coalesce(nullif(i.valuation_rate, 0), i.standard_rate) as rate, coalesce(sum(s.actual_qty), 0) as qty,
			max(s.last_updated) as last_movement
		from `tabIngredient` i {join}
		where {" and ".join(conditions)}
		group by i.name, i.ingredient_group, i.stock_unit, i.reorder_level, i.reorder_qty, i.valuation_rate, i.standard_rate
		order by i.ingredient_group, i.name""",
		values,
		as_dict=True,
	)
	data = []
	for r in rows:
		status = calc.stock_status(r.qty, r.reorder_level)
		if filters.only_low and status == "OK":
			continue
		r.update(
			{
				"status": status,
				"value": calc.money(max(flt(r.qty), 0) * flt(r.rate)),
				"to_order": flt(r.reorder_qty)
				if status != "OK" and flt(r.reorder_qty)
				else (max(flt(r.reorder_level) - flt(r.qty), 0) if status != "OK" else 0),
			}
		)
		data.append(r)
	summary = [
		{"label": _("Stock Value"), "value": sum(r["value"] for r in data), "datatype": "Currency"},
		{
			"label": _("Low"),
			"value": sum(1 for r in data if r["status"] == "Low"),
			"datatype": "Int",
			"indicator": "Orange",
		},
		{
			"label": _("Out of Stock"),
			"value": sum(1 for r in data if r["status"] == "Out"),
			"datatype": "Int",
			"indicator": "Red",
		},
	]
	return columns(), data, None, None, summary


def columns():
	return [
		{
			"fieldname": "ingredient",
			"label": _("Ingredient"),
			"fieldtype": "Link",
			"options": "Ingredient",
			"width": 180,
		},
		{"fieldname": "ingredient_group", "label": _("Group"), "fieldtype": "Data", "width": 110},
		{"fieldname": "qty", "label": _("In Stock"), "fieldtype": "Float", "precision": 3, "width": 100},
		{"fieldname": "stock_unit", "label": _("Unit"), "fieldtype": "Data", "width": 70},
		{"fieldname": "rate", "label": _("Rate"), "fieldtype": "Currency", "width": 100},
		{"fieldname": "value", "label": _("Value"), "fieldtype": "Currency", "width": 120},
		{
			"fieldname": "reorder_level",
			"label": _("Reorder Level"),
			"fieldtype": "Float",
			"precision": 3,
			"width": 110,
		},
		{"fieldname": "status", "label": _("Status"), "fieldtype": "Data", "width": 80},
		{
			"fieldname": "to_order",
			"label": _("Suggested Order"),
			"fieldtype": "Float",
			"precision": 3,
			"width": 120,
		},
		{"fieldname": "last_movement", "label": _("Last Movement"), "fieldtype": "Datetime", "width": 150},
	]
