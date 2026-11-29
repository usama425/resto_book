"""Menu rules: channel prices, modifier choices and when a dish can be ordered."""

import json

import frappe
from frappe import _
from frappe.utils import flt, get_time, now_datetime

from resto_book.utils import calculations as calc
from resto_book.utils.permissions import require_roles


def channel_rate(menu_item: str, order_channel: str | None = None) -> float:
	"""Price of a dish on a channel: its own channel price, else the menu price plus the channel markup."""
	price = flt(frappe.get_cached_value("Menu Item", menu_item, "price"))
	if not order_channel:
		return calc.money(price)
	override = frappe.db.get_value(
		"Menu Item Price",
		{"parent": menu_item, "parenttype": "Menu Item", "order_channel": order_channel},
		"price",
	)
	markup = flt(frappe.get_cached_value("Order Channel", order_channel, "price_markup_percent"))
	return calc.channel_price(price, markup, override)


def modifier_groups(menu_item: str) -> list[dict]:
	"""Modifier groups offered for a dish, with their options."""
	names = frappe.get_all(
		"Menu Item Modifier",
		filters={"parent": menu_item, "parenttype": "Menu Item"},
		pluck="modifier_group",
		order_by="idx",
	)
	groups = []
	for name in names:
		group = frappe.get_cached_doc("Modifier Group", name)
		groups.append(
			{
				"group": group.name,
				"min": group.min_select or 0,
				"max": group.max_select or 0,
				"options": [
					{
						"option": o.option_name,
						"price_delta": flt(o.price_delta),
						"is_default": o.is_default,
						"ingredient": o.ingredient,
						"ingredient_qty": flt(o.ingredient_qty),
					}
					for o in group.options
				],
			}
		)
	return groups


def parse_choices(modifier_data) -> list[dict]:
	"""Stored choices: a JSON list of {"group", "option"}."""
	if not modifier_data:
		return []
	if isinstance(modifier_data, str):
		try:
			modifier_data = json.loads(modifier_data)
		except ValueError:
			frappe.throw(_("The dish options could not be read."))
	return [c for c in modifier_data if isinstance(c, dict) and c.get("group") and c.get("option")]


def price_choices(menu_item: str, modifier_data) -> dict:
	"""Validate a dish's options and price them. Returns display text, extra price and the clean choices."""
	choices = parse_choices(modifier_data)
	groups = {g["group"]: g for g in modifier_groups(menu_item)}
	chosen = {}
	for c in choices:
		chosen.setdefault(c["group"], []).append(c["option"])
	rules = {
		name: {"min": g["min"], "max": g["max"], "options": {o["option"] for o in g["options"]}}
		for name, g in groups.items()
	}
	problems = calc.validate_modifier_choice(rules, chosen)
	if problems:
		frappe.throw(_("{0}: {1}").format(menu_item, "; ".join(problems)), title=_("Check the Options"))
	amount = 0.0
	labels = []
	for c in choices:
		option = next(o for o in groups[c["group"]]["options"] if o["option"] == c["option"])
		amount += option["price_delta"]
		labels.append(c["option"])
	return {
		"modifiers": ", ".join(labels),
		"modifier_amount": calc.money(amount),
		"modifier_data": json.dumps(choices) if choices else "",
	}


def default_choices(menu_item: str) -> list[dict]:
	return [
		{"group": g["group"], "option": o["option"]}
		for g in modifier_groups(menu_item)
		for o in g["options"]
		if o["is_default"]
	]


def orderable(menu_item: str, at=None) -> tuple[bool, str]:
	"""Whether a dish can be ordered now (on the menu, not sold out, inside its time window)."""
	item = frappe.get_cached_value(
		"Menu Item", menu_item, ["is_active", "available", "available_from", "available_to"], as_dict=True
	)
	if not item:
		return False, _("{0} is not on the menu.").format(menu_item)
	if not item.is_active:
		return False, _("{0} is not on the menu.").format(menu_item)
	if not item.available:
		return False, _("{0} has sold out.").format(menu_item)
	if item.available_from and item.available_to:
		now = get_time(at or now_datetime())
		start, end = get_time(item.available_from), get_time(item.available_to)
		inside = start <= now <= end if start <= end else (now >= start or now <= end)
		if not inside:
			return False, _("{0} is only served between {1} and {2}.").format(
				menu_item, start.strftime("%H:%M"), end.strftime("%H:%M")
			)
	return True, ""


@frappe.whitelist()
def set_availability(menu_item: str, available: int | str):
	"""86 a dish (or bring it back) from the POS or the kitchen display."""
	require_roles(
		"Kitchen Staff", "Restaurant Waiter", "Restaurant Cashier", action=_("change what is available")
	)
	if not frappe.db.exists("Menu Item", menu_item):
		frappe.throw(_("Menu Item {0} not found.").format(menu_item))
	value = 1 if str(available) in ("1", "true", "True") else 0
	frappe.db.set_value("Menu Item", menu_item, "available", value)
	frappe.clear_document_cache("Menu Item", menu_item)
	from resto_book.utils.notify import broadcast

	broadcast("resto_menu_update", {"menu_item": menu_item, "available": value})
	return value
