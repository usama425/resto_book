# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""Menu engineering (Kasavana & Smith): every dish is a Star, Plowhorse, Puzzle or Dog from how well it sells
and how much it earns per portion."""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, nowdate

from resto_book.utils import calculations as calc
from resto_book.utils.recipes import portion_cost
from resto_book.utils.settings import get_settings

ADVICE = {
	"Star": "Keep: feature it and protect its quality.",
	"Plowhorse": "Popular but low margin: re-cost the recipe or nudge the price.",
	"Puzzle": "Profitable but slow: move it up the menu or have staff recommend it.",
	"Dog": "Neither: replace or rework it.",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	start = getdate(filters.from_date or add_days(nowdate(), -30))
	end = getdate(filters.to_date or nowdate())
	conditions = ["o.docstatus = 1", "o.business_date between %(start)s and %(end)s", "i.qty > 0"]
	values = {"start": start, "end": end}
	if filters.outlet:
		conditions.append("o.outlet = %(outlet)s")
		values["outlet"] = filters.outlet
	rows = frappe.db.sql(
		f"""select i.menu_item, sum(i.qty) as qty, sum(i.amount) as revenue, sum(i.food_cost) as cost
		from `tabRestaurant Order Item` i join `tabRestaurant Order` o on o.name = i.parent
		where {" and ".join(conditions)} and i.parenttype = 'Restaurant Order'
		group by i.menu_item""",
		values,
		as_dict=True,
	)
	settings = get_settings()
	categories = {
		m.name: m.category
		for m in frappe.get_all(
			"Menu Item",
			fields=["name", "category"],
			filters={"category": filters.category} if filters.category else {},
		)
	}
	items = []
	for r in rows:
		if r.menu_item not in categories:
			continue
		qty = flt(r.qty)
		price = (
			calc.net_price(flt(r.revenue) / qty, settings.tax_rate, cint(settings.prices_include_tax))
			if qty
			else 0
		)
		cost = flt(r.cost) / qty if qty and flt(r.cost) else portion_cost(r.menu_item)
		items.append(
			{
				"name": r.menu_item,
				"category": categories[r.menu_item],
				"qty": qty,
				"price": calc.money(price),
				"cost": calc.money(cost),
				"contribution": calc.money(price - cost),
			}
		)
	data = calc.menu_engineering(items)
	for d in data:
		d["menu_item"] = d.pop("name")
		d["total_contribution"] = calc.money(d["contribution"] * d["qty"])
		d["food_cost_percent"] = round(calc.pct(d["cost"], d["price"]), 1)
		d["advice"] = _(ADVICE[d["classification"]])
	order = {"Star": 0, "Plowhorse": 1, "Puzzle": 2, "Dog": 3}
	data.sort(key=lambda d: (order[d["classification"]], -d["total_contribution"]))
	counts = defaultdict(int)
	for d in data:
		counts[d["classification"]] += 1
	summary = [
		{"label": _(label), "value": counts[label], "datatype": "Int", "indicator": color}
		for label, color in (("Star", "Green"), ("Plowhorse", "Blue"), ("Puzzle", "Orange"), ("Dog", "Red"))
	]
	summary.append(
		{
			"label": _("Total Contribution"),
			"value": sum(d["total_contribution"] for d in data),
			"datatype": "Currency",
		}
	)
	chart = (
		{
			"data": {
				"labels": [d["menu_item"] for d in data[:20]],
				"datasets": [
					{"name": _("Contribution"), "values": [d["total_contribution"] for d in data[:20]]}
				],
			},
			"type": "bar",
			"colors": ["#16a34a"],
			"fieldtype": "Currency",
		}
		if data
		else None
	)
	return columns(), data, None, chart, summary


def columns():
	currency = {"fieldtype": "Currency", "width": 110}
	return [
		{
			"fieldname": "menu_item",
			"label": _("Dish"),
			"fieldtype": "Link",
			"options": "Menu Item",
			"width": 190,
		},
		{
			"fieldname": "category",
			"label": _("Category"),
			"fieldtype": "Link",
			"options": "Menu Category",
			"width": 120,
		},
		{"fieldname": "qty", "label": _("Sold"), "fieldtype": "Float", "precision": 0, "width": 70},
		{"fieldname": "mix_percent", "label": _("Menu Mix"), "fieldtype": "Percent", "width": 90},
		{"fieldname": "price", "label": _("Avg Price (net)"), **currency},
		{"fieldname": "cost", "label": _("Food Cost"), **currency},
		{"fieldname": "food_cost_percent", "label": _("Food Cost %"), "fieldtype": "Percent", "width": 100},
		{"fieldname": "contribution", "label": _("Margin per Portion"), **currency},
		{"fieldname": "total_contribution", "label": _("Total Margin"), **currency},
		{"fieldname": "classification", "label": _("Class"), "fieldtype": "Data", "width": 100},
		{"fieldname": "advice", "label": _("What to Do"), "fieldtype": "Data", "width": 300},
	]
