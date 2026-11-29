"""Role helpers. Row-level rules are simple in a restaurant: staff work on their outlet's documents, and costs
are hidden from front-of-house roles through permission level 1 fields."""

import frappe
from frappe import _

MANAGER_ROLES = {"System Manager", "Restaurant Manager"}
APP_ROLES = MANAGER_ROLES | {
	"Restaurant Cashier",
	"Restaurant Waiter",
	"Kitchen Staff",
	"Restaurant Storekeeper",
}


def roles(user=None) -> set:
	return set(frappe.get_roles(user or frappe.session.user))


def is_manager(user=None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(roles(user) & MANAGER_ROLES)


def has_any(*wanted, user=None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or bool(roles(user) & (set(wanted) | MANAGER_ROLES))


def require_roles(*wanted, action: str = ""):
	if not has_any(*wanted):
		frappe.throw(
			_("You are not allowed to {0}.").format(action or _("do this")),
			frappe.PermissionError,
		)


def has_app_permission() -> bool:
	return frappe.session.user == "Administrator" or bool(roles() & APP_ROLES)
