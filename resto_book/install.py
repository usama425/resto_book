import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from resto_book.utils.settings import erpnext_installed

ROLES = {
	# role: desk access
	"Restaurant Manager": 1,
	"Restaurant Cashier": 1,
	"Restaurant Waiter": 1,
	"Kitchen Staff": 1,
	"Restaurant Storekeeper": 1,
}

OUTLET = "Main Restaurant"
OPENING_HOURS = [
	(day, "12:00:00", "23:00:00") for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Sunday")
] + [(day, "12:00:00", "01:00:00") for day in ("Friday", "Saturday")]
STATIONS = [
	# name, colour, target minutes
	("Hot Kitchen", "#ef4444", 12),
	("Grill", "#f97316", 15),
	("Cold Kitchen", "#06b6d4", 8),
	("Pastry", "#a855f7", 10),
	("Bar", "#22c55e", 5),
]
CHANNELS = [
	# name, order type, commission %, price markup %
	("Dine-in", "Dine-in", 0, 0),
	("Takeaway", "Takeaway", 0, 0),
	("Own Delivery", "Delivery", 0, 0),
	("Delivery App", "Delivery", 25, 15),
]
PAYMENT_METHODS = [
	# name, type, order
	("Cash", "Cash", 1),
	("Card", "Card", 2),
	("Digital Wallet", "Digital Wallet", 3),
	("Delivery App", "Delivery App", 4),
	("Gift Voucher", "Voucher", 5),
]


def get_custom_fields() -> dict:
	"""Accounting fields added to RestoBook's own DocTypes when ERPNext is installed."""
	ro = {"read_only": 1, "no_copy": 1}

	def account(fieldname, label, after, description=None):
		field = {
			"fieldname": fieldname,
			"fieldtype": "Link",
			"label": label,
			"options": "Account",
			"insert_after": after,
		}
		if description:
			field["description"] = description
		return field

	return {
		"RestoBook Settings": [
			{
				"fieldname": "accounting_tab",
				"fieldtype": "Tab Break",
				"label": "Accounting",
				"insert_after": "denominations",
			},
			{
				"fieldname": "accounting_section",
				"fieldtype": "Section Break",
				"label": "ERPNext",
				"insert_after": "accounting_tab",
				"description": "Used to book each Day Closing as a draft Journal Entry.",
			},
			{
				"fieldname": "company",
				"fieldtype": "Link",
				"label": "Company",
				"options": "Company",
				"insert_after": "accounting_section",
			},
			{
				"fieldname": "cost_center",
				"fieldtype": "Link",
				"label": "Cost Center",
				"options": "Cost Center",
				"insert_after": "company",
			},
			{"fieldname": "accounting_column", "fieldtype": "Column Break", "insert_after": "cost_center"},
			account(
				"sales_account",
				"Sales Account",
				"accounting_column",
				"Food and beverage income (tax excluded).",
			),
			account(
				"service_charge_account",
				"Service Charge Account",
				"sales_account",
				"Optional; otherwise service charge stays in sales.",
			),
			account("tax_account", "Tax Account", "service_charge_account"),
			{"fieldname": "accounting_column_2", "fieldtype": "Column Break", "insert_after": "tax_account"},
			account("tips_account", "Tips Payable Account", "accounting_column_2", "Tips owed to staff."),
			account("cash_over_short_account", "Cash Over / Short Account", "tips_account"),
		],
		"Restaurant Payment Method": [
			account(
				"account",
				"Account",
				"fee_percent",
				"Debited with this method's takings (cash, bank, clearing account).",
			),
		],
		"Day Closing": [
			{
				"fieldname": "journal_entry",
				"fieldtype": "Link",
				"label": "Journal Entry",
				"options": "Journal Entry",
				"insert_after": "remarks",
				"allow_on_submit": 1,
				**ro,
			}
		],
	}


def sync_custom_fields():
	if erpnext_installed():
		create_custom_fields(get_custom_fields(), update=True)


def after_install():
	create_roles()
	create_masters()
	setup_settings()
	sync_custom_fields()
	frappe.db.commit()
	print(_("RestoBook installed. Open /desk/restobook to get started."))


def after_migrate():
	# ERPNext may be installed after RestoBook, so (re)apply the accounting fields on every migrate.
	sync_custom_fields()


def before_tests():
	frappe.clear_cache()
	after_install()


def before_uninstall():
	for doctype, fields in get_custom_fields().items():
		for field in fields:
			frappe.db.delete("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})


def create_roles():
	for role, desk_access in ROLES.items():
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk_access}).insert(
				ignore_permissions=True
			)


def create_masters():
	if not frappe.db.exists("Restaurant Outlet", OUTLET) and not frappe.db.count("Restaurant Outlet"):
		frappe.get_doc(
			{
				"doctype": "Restaurant Outlet",
				"outlet_name": OUTLET,
				"outlet_type": "Restaurant",
				"business_day_cutoff": "04:00:00",
				"opening_hours": [{"weekday": d, "opens_at": o, "closes_at": c} for d, o, c in OPENING_HOURS],
			}
		).insert(ignore_permissions=True)
	for name, color, minutes in STATIONS:
		if not frappe.db.exists("Kitchen Station", name):
			frappe.get_doc(
				{
					"doctype": "Kitchen Station",
					"station_name": name,
					"color": color,
					"target_minutes": minutes,
				}
			).insert(ignore_permissions=True)
	for name, order_type, commission, markup in CHANNELS:
		if not frappe.db.exists("Order Channel", name):
			frappe.get_doc(
				{
					"doctype": "Order Channel",
					"channel_name": name,
					"order_type": order_type,
					"commission_percent": commission,
					"price_markup_percent": markup,
				}
			).insert(ignore_permissions=True)
	for name, payment_type, order in PAYMENT_METHODS:
		if not frappe.db.exists("Restaurant Payment Method", name):
			frappe.get_doc(
				{
					"doctype": "Restaurant Payment Method",
					"method_name": name,
					"payment_type": payment_type,
					"sort_order": order,
				}
			).insert(ignore_permissions=True)


def setup_settings():
	settings = frappe.get_single("RestoBook Settings")
	for df in settings.meta.fields:
		if (
			df.default
			and df.fieldtype not in ("Section Break", "Column Break", "Tab Break", "Check")
			and settings.get(df.fieldname) in (None, "", 0)
		):
			settings.set(df.fieldname, df.default)
	if not settings.default_outlet:
		settings.default_outlet = frappe.db.get_value(
			"Restaurant Outlet", {"is_active": 1}, "name", order_by="creation asc"
		)
	settings.flags.ignore_mandatory = True
	settings.flags.ignore_permissions = True
	settings.save()
