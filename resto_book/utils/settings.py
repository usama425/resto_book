import frappe
from frappe import _

SETTINGS = "RestoBook Settings"


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def setting(fieldname, default=None):
	value = get_settings().get(fieldname)
	return default if value in (None, "") else value


def settings_link() -> str:
	return '<a href="/desk/restobook-settings">' + _("RestoBook Settings") + "</a>"


def default_outlet() -> str | None:
	outlet = setting("default_outlet")
	if outlet and frappe.db.get_value("Restaurant Outlet", outlet, "is_active"):
		return outlet
	return frappe.db.get_value("Restaurant Outlet", {"is_active": 1}, "name", order_by="creation asc")


def require_outlet(doc):
	"""Fill an empty outlet from the settings (or the only active outlet)."""
	if not doc.get("outlet"):
		doc.outlet = default_outlet()
	if not doc.outlet:
		frappe.throw(_("Create a Restaurant Outlet first."), title=_("Setup Required"))
	return doc.outlet


def erpnext_installed() -> bool:
	return "erpnext" in frappe.get_installed_apps()
