"""Ingredient stock: a ledger of every movement, per-outlet balances, moving-average valuation,
low-stock alerts and automatically marking dishes unavailable when an ingredient runs out.

Quantities are in each ingredient's stock unit. Purchases set the valuation rate (moving average); sales,
wastage and count adjustments move stock out at the current valuation rate.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime, nowdate, nowtime

from resto_book.utils import calculations as calc
from resto_book.utils.notify import broadcast, notify, users_with_role
from resto_book.utils.settings import get_settings


def bin_name(ingredient: str, outlet: str) -> str:
	return f"{ingredient} @ {outlet}"


def ensure_bin(ingredient: str, outlet: str) -> str:
	name = bin_name(ingredient, outlet)
	if not frappe.db.exists("Ingredient Stock", name):
		doc = frappe.get_doc(
			{"doctype": "Ingredient Stock", "ingredient": ingredient, "outlet": outlet, "actual_qty": 0}
		)
		doc.flags.ignore_permissions = True
		doc.insert(ignore_if_duplicate=True)
	return name


def outlet_qty(ingredient: str, outlet: str) -> float:
	return flt(frappe.db.get_value("Ingredient Stock", bin_name(ingredient, outlet), "actual_qty"))


def post_movement(
	*,
	ingredient: str,
	outlet: str,
	qty: float,
	reason: str,
	voucher_type: str,
	voucher_no: str,
	posting_date=None,
	posting_time=None,
	rate: float | None = None,
	remarks: str | None = None,
) -> dict:
	"""Record one stock movement. `qty` is positive for stock in, negative for stock out. Returns the value."""
	qty = flt(qty, 6)
	if not qty:
		return {"value": 0.0, "rate": 0.0}
	item = frappe.db.get_value(
		"Ingredient",
		ingredient,
		["stock_unit", "valuation_rate", "standard_rate", "stock_qty"],
		as_dict=True,
		for_update=True,
	)
	if not item:
		frappe.throw(_("Ingredient {0} not found.").format(ingredient))
	current_rate = flt(item.valuation_rate) or flt(item.standard_rate)
	if reason == "Purchase" and qty > 0:
		used_rate = flt(rate)
		new_rate = calc.moving_average(item.stock_qty, current_rate, qty, used_rate)
		frappe.db.set_value(
			"Ingredient",
			ingredient,
			{"valuation_rate": flt(new_rate, 6), "last_purchase_rate": used_rate},
			update_modified=False,
		)
	else:
		used_rate = flt(rate) if rate is not None else current_rate
	name = ensure_bin(ingredient, outlet)
	if qty < 0 and not cint(get_settings().allow_negative_stock):
		available = outlet_qty(ingredient, outlet)
		if available + qty < -1e-9:
			frappe.throw(
				_("Not enough {0} at {1}: {2} {3} in stock, {4} needed.").format(
					ingredient, outlet, flt(available, 3), item.stock_unit, flt(-qty, 3)
				),
				title=_("Insufficient Stock"),
			)
	frappe.db.sql(
		"update `tabIngredient Stock` set actual_qty = actual_qty + %s, last_updated = %s where name = %s",
		(qty, now_datetime(), name),
	)
	value = calc.money(qty * used_rate)
	entry = frappe.get_doc(
		{
			"doctype": "Ingredient Ledger Entry",
			"posting_date": posting_date or nowdate(),
			"posting_time": posting_time or nowtime(),
			"outlet": outlet,
			"ingredient": ingredient,
			"qty_change": qty,
			"unit": item.stock_unit,
			"qty_after": outlet_qty(ingredient, outlet),
			"valuation_rate": used_rate,
			"value_change": value,
			"reason": reason,
			"voucher_type": voucher_type,
			"voucher_no": voucher_no,
			"remarks": remarks,
		}
	)
	entry.flags.ignore_permissions = True
	entry.insert()
	refresh_ingredient(ingredient)
	return {"value": value, "rate": used_rate}


def cancel_movements(voucher_type: str, voucher_no: str) -> float:
	"""Reverse every movement of a document: balances go back, and a cancelled purchase leaves the average."""
	rows = frappe.get_all(
		"Ingredient Ledger Entry",
		filters={"voucher_type": voucher_type, "voucher_no": voucher_no, "is_cancelled": 0},
		fields=["name", "ingredient", "outlet", "qty_change", "valuation_rate", "reason", "value_change"],
	)
	total = 0.0
	touched = set()
	for row in rows:
		item = frappe.db.get_value(
			"Ingredient", row.ingredient, ["valuation_rate", "stock_qty"], as_dict=True, for_update=True
		)
		if row.reason == "Purchase" and flt(row.qty_change) > 0 and item:
			new_rate = calc.reverse_average(
				item.stock_qty, item.valuation_rate, row.qty_change, row.valuation_rate
			)
			frappe.db.set_value(
				"Ingredient", row.ingredient, "valuation_rate", flt(new_rate, 6), update_modified=False
			)
		frappe.db.sql(
			"update `tabIngredient Stock` set actual_qty = actual_qty - %s, last_updated = %s where name = %s",
			(row.qty_change, now_datetime(), bin_name(row.ingredient, row.outlet)),
		)
		frappe.db.set_value("Ingredient Ledger Entry", row.name, "is_cancelled", 1, update_modified=False)
		total += flt(row.value_change)
		touched.add(row.ingredient)
	for ingredient in touched:
		refresh_ingredient(ingredient)
	return total


def refresh_ingredient(ingredient: str):
	"""Total stock, value and status on the ingredient. A change of status raises alerts once."""
	qty = flt(
		frappe.db.sql("select sum(actual_qty) from `tabIngredient Stock` where ingredient = %s", ingredient)[
			0
		][0]
	)
	item = frappe.db.get_value(
		"Ingredient",
		ingredient,
		["valuation_rate", "standard_rate", "reorder_level", "stock_status"],
		as_dict=True,
	)
	status = calc.stock_status(qty, item.reorder_level)
	frappe.db.set_value(
		"Ingredient",
		ingredient,
		{
			"stock_qty": flt(qty, 6),
			"stock_value": calc.money(max(qty, 0) * (flt(item.valuation_rate) or flt(item.standard_rate))),
			"stock_status": status,
		},
		update_modified=False,
	)
	if status != item.stock_status:
		on_status_change(ingredient, item.stock_status, status)


def on_status_change(ingredient: str, old: str, new: str):
	settings = get_settings()
	if new in ("Low", "Out") and cint(settings.low_stock_alerts):
		subject = (
			_("{0} has run out").format(ingredient)
			if new == "Out"
			else _("{0} is below its reorder level").format(ingredient)
		)
		users = set(users_with_role("Restaurant Storekeeper")) | set(users_with_role("Restaurant Manager"))
		notify(users, subject, doctype="Ingredient", name=ingredient)
	if new == "Out" and cint(settings.auto_86_out_of_stock):
		mark_dishes_unavailable(ingredient)


def mark_dishes_unavailable(ingredient: str) -> list[str]:
	"""86 every dish whose active recipe needs an ingredient that ran out."""
	from resto_book.utils.recipes import recipes_using

	recipes = recipes_using(ingredient=ingredient)
	dishes = (
		frappe.get_all(
			"Recipe",
			filters={"name": ("in", list(recipes)), "recipe_type": "Menu Item", "is_active": 1},
			pluck="menu_item",
		)
		if recipes
		else []
	)
	dishes = [d for d in dishes if d and frappe.db.get_value("Menu Item", d, "available")]
	for dish in dishes:
		frappe.db.set_value("Menu Item", dish, "available", 0)
		frappe.clear_document_cache("Menu Item", dish)
		broadcast("resto_menu_update", {"menu_item": dish, "available": 0})
	if dishes:
		notify(
			set(users_with_role("Kitchen Staff")) | set(users_with_role("Restaurant Manager")),
			_("{0} ran out: {1} marked unavailable").format(ingredient, ", ".join(dishes)),
			doctype="Ingredient",
			name=ingredient,
		)
	return dishes


def post_consumption(doc, consumption: dict, reason: str, posting_date=None, remarks=None) -> float:
	"""Move out ingredients for a document (sale or wasted dishes). Returns the cost."""
	total = 0.0
	for ingredient, qty in sorted(consumption.items()):
		result = post_movement(
			ingredient=ingredient,
			outlet=doc.outlet,
			qty=-flt(qty),
			reason=reason,
			voucher_type=doc.doctype,
			voucher_no=doc.name,
			posting_date=posting_date,
			remarks=remarks,
		)
		total += -result["value"]
	return calc.money(total)
