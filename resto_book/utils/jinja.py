"""Helpers available in RestoBook print formats and web pages (see `jinja` in hooks.py)."""

import frappe


def get_outlet(outlet: str | None = None):
	if not outlet:
		return frappe._dict()
	return frappe._dict(
		frappe.db.get_value(
			"Restaurant Outlet",
			outlet,
			["outlet_name", "address", "phone", "email", "logo", "receipt_header", "receipt_footer"],
			as_dict=True,
		)
		or {}
	)


def get_resto_settings():
	return frappe.get_cached_doc("RestoBook Settings")
