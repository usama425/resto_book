"""Test data builders: the sample restaurant (see utils/demo.py) plus small helpers."""

import frappe
from frappe.utils import flt


def sample_restaurant() -> str:
	"""Outlet, stations, menu, recipes, ingredients with opening stock and tables. Returns the outlet."""
	from resto_book.install import create_masters, create_roles, setup_settings
	from resto_book.utils.demo import create_sample_restaurant
	from resto_book.utils.recipes import reset_cache
	from resto_book.utils.settings import default_outlet

	reset_cache()
	create_roles()
	create_masters()
	setup_settings()
	create_sample_restaurant()
	return default_outlet()


def table(outlet: str, number: str) -> str:
	return f"{outlet} - {number}"


def make_order(outlet: str, items, order_type="Dine-in", table_no="T1", **values):
	"""items: (dish, qty) or (dish, qty, modifier_data)."""
	doc = frappe.get_doc(
		{
			"doctype": "Restaurant Order",
			"outlet": outlet,
			"order_type": order_type,
			"table": table(outlet, table_no) if order_type == "Dine-in" else None,
			"covers": 2 if order_type == "Dine-in" else 0,
			"items": [
				{"menu_item": i[0], "qty": i[1], "modifier_data": i[2] if len(i) > 2 else ""} for i in items
			],
			**values,
		}
	).insert()
	return doc


def pay(order, method="Card", tendered=None):
	order.reload()
	order.append("payments", {"payment_method": method, "tendered": tendered or 0})
	order.save()
	order.submit()
	return order


def stock(ingredient: str, outlet: str) -> float:
	return flt(frappe.db.get_value("Ingredient Stock", f"{ingredient} @ {outlet}", "actual_qty"))
