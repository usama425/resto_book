"""Whitelisted endpoints for the POS, kitchen display, floor plan and the public booking pages."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, flt, get_datetime, get_url, getdate, now_datetime, nowdate

from resto_book.utils import calculations as calc
from resto_book.utils import kitchen
from resto_book.utils.menu import channel_rate, default_choices, modifier_groups
from resto_book.utils.orders import OPEN_STATUSES
from resto_book.utils.permissions import has_any, is_manager, require_roles
from resto_book.utils.reservations import available_slots
from resto_book.utils.settings import default_outlet, get_settings

FRONT_OF_HOUSE = ("Restaurant Cashier", "Restaurant Waiter")
KITCHEN = ("Kitchen Staff", "Restaurant Waiter", "Restaurant Cashier")


def _payload(value) -> dict:
	if isinstance(value, str):
		return frappe.parse_json(value) or {}
	return value or {}


def _order_response(doc) -> dict:
	"""The order as this user may see it: food cost, commission and net revenue (permission level 1) are
	left out for waiters and cashiers, as they are on the form and in the REST API."""
	doc.apply_fieldlevel_read_permissions()
	return doc.as_dict()


# ---------------------------------------------------------------- POS
@frappe.whitelist()
def get_pos_data(outlet: str | None = None):
	require_roles(*FRONT_OF_HOUSE, action=_("use the POS"))
	outlet = outlet or default_outlet()
	settings = get_settings()
	return {
		"outlet": outlet,
		"outlets": frappe.get_all("Restaurant Outlet", filters={"is_active": 1}, pluck="name"),
		"settings": {
			"currency": frappe.db.get_default("currency"),
			"tax_label": settings.tax_label or _("Tax"),
			"tax_rate": flt(settings.tax_rate),
			"prices_include_tax": cint(settings.prices_include_tax),
			"service_charge_percent": flt(settings.service_charge_percent),
			"service_charge_on": settings.service_charge_on,
			"round_total_to": flt(settings.round_total_to),
			"max_cashier_discount_percent": flt(settings.max_cashier_discount_percent),
		},
		"categories": frappe.get_all(
			"Menu Category",
			filters={"is_active": 1},
			fields=["name", "color", "course", "display_order"],
			order_by="display_order asc, name asc",
		),
		"items": frappe.get_all(
			"Menu Item",
			filters={"is_active": 1},
			fields=[
				"name",
				"item_name",
				"category",
				"price",
				"available",
				"image",
				"course",
				"kitchen_station",
				"is_vegetarian",
				"is_vegan",
				"is_spicy",
				"available_from",
				"available_to",
			],
			order_by="item_name asc",
		),
		"with_options": frappe.get_all(
			"Menu Item Modifier", filters={"parenttype": "Menu Item"}, pluck="parent", distinct=True
		),
		"channels": frappe.get_all(
			"Order Channel",
			filters={"is_active": 1},
			fields=["name", "order_type", "price_markup_percent", "color"],
		),
		"payment_methods": frappe.get_all(
			"Restaurant Payment Method",
			filters={"is_active": 1},
			fields=["name", "payment_type", "is_cash"],
			order_by="sort_order asc, name asc",
		),
		"tables": frappe.get_all(
			"Dining Table",
			filters={"outlet": outlet, "is_active": 1},
			fields=["name", "table_number", "area", "seats", "status", "current_order"],
			order_by="sort_order asc, table_number asc",
		),
		"open_orders": open_orders(outlet),
		"can_bill": has_any("Restaurant Cashier"),
		"is_manager": is_manager(),
	}


def open_orders(outlet: str) -> list[dict]:
	return frappe.get_all(
		"Restaurant Order",
		filters={"outlet": outlet, "docstatus": 0, "status": ("in", OPEN_STATUSES)},
		fields=[
			"name",
			"title",
			"order_type",
			"table",
			"grand_total",
			"status",
			"kitchen_status",
			"opened_on",
			"customer_name",
		],
		order_by="opened_on asc",
	)


@frappe.whitelist()
def get_item_options(menu_item: str, order_channel: str | None = None):
	require_roles(*FRONT_OF_HOUSE, action=_("use the POS"))
	groups = modifier_groups(menu_item)
	for group in groups:
		for option in group["options"]:
			option.pop("ingredient", None)
			option.pop("ingredient_qty", None)
	return {
		"rate": channel_rate(menu_item, order_channel),
		"groups": groups,
		"defaults": default_choices(menu_item),
	}


@frappe.whitelist()
def get_order(name: str):
	doc = frappe.get_doc("Restaurant Order", name)
	doc.check_permission("read")
	return _order_response(doc)


ORDER_FIELDS = (
	"outlet",
	"order_type",
	"order_channel",
	"table",
	"covers",
	"customer_name",
	"customer_phone",
	"delivery_address",
	"notes",
	"discount_type",
	"discount_value",
	"discount_reason",
	"tip_amount",
)


def _apply(doc, data: dict):
	"""Copy POS fields and lines onto an order. Lines are matched by row name; unsent lines left out are
	dropped, sent lines can only be reduced (with a void reason)."""
	for field in ORDER_FIELDS:
		if field in data:
			doc.set(field, data.get(field))
	if "items" in data:
		existing = {r.name: r for r in doc.items}
		seen = set()
		for line in data.get("items") or []:
			row = existing.get(line.get("name"))
			if row:
				seen.add(row.name)
				row.qty = flt(line.get("qty"))
				row.notes = line.get("notes")
				row.void_reason = line.get("void_reason") or row.void_reason
				if not flt(row.sent_qty):
					row.modifier_data = line.get("modifier_data") or ""
			else:
				doc.append(
					"items",
					{
						"menu_item": line.get("menu_item"),
						"qty": flt(line.get("qty")) or 1,
						"notes": line.get("notes"),
						"modifier_data": line.get("modifier_data") or "",
					},
				)
		for name, row in existing.items():
			if name not in seen:
				if flt(row.sent_qty):
					frappe.throw(
						_(
							"{0} was already sent to the kitchen. Set its quantity to 0 with a void reason instead."
						).format(row.item_name)
					)
				doc.remove(row)
	if "payments" in data:
		doc.set("payments", [])
		for p in data.get("payments") or []:
			if p.get("payment_method"):
				doc.append(
					"payments",
					{
						"payment_method": p.get("payment_method"),
						"amount": flt(p.get("amount")) or None,
						"tendered": flt(p.get("tendered")),
						"reference": p.get("reference"),
					},
				)


@frappe.whitelist(methods=["POST"])
def save_order(order):
	data = _payload(order)
	if data.get("name"):
		doc = frappe.get_doc("Restaurant Order", data["name"])
		doc.check_permission("write")
		if doc.docstatus != 0:
			frappe.throw(_("This order is already closed."))
	else:
		doc = frappe.new_doc("Restaurant Order")
		doc.check_permission("create")
	_apply(doc, data)
	doc.save()
	return _order_response(doc)


@frappe.whitelist(methods=["POST"])
def send_order(order):
	saved = save_order(order)
	doc = frappe.get_doc("Restaurant Order", saved["name"])
	tickets = kitchen.send_to_kitchen(doc)
	doc.reload()
	return {"order": _order_response(doc), "tickets": tickets}


@frappe.whitelist(methods=["POST"])
def pay_order(order):
	"""Record the payments and close the bill."""
	data = _payload(order)
	saved = save_order(data)
	doc = frappe.get_doc("Restaurant Order", saved["name"])
	doc.check_permission("submit")
	doc.submit()
	return _order_response(doc)


# ---------------------------------------------------------------- kitchen display
@frappe.whitelist()
def get_kitchen_tickets(outlet: str | None = None, station: str | None = None, recent_minutes: int = 15):
	require_roles(*KITCHEN, action=_("view the kitchen display"))
	settings = get_settings()
	outlet = outlet or default_outlet()
	now = now_datetime()
	conditions = ["k.outlet = %(outlet)s"]
	if station:
		conditions.append(
			"(k.kitchen_station = %(station)s or k.kitchen_station is null or k.kitchen_station = '')"
		)
	tickets = frappe.db.sql(
		f"""select k.name, k.kot_no, k.kot_type, k.status, k.priority, k.kitchen_station, k.table, k.order_type,
			k.covers, k.notes, k.fired_on, k.started_on, k.ready_on, k.restaurant_order, k.waiter
		from `tabKitchen Order` k
		where {" and ".join(conditions)}
			and (k.status in ('Queued', 'In Progress') or (k.status = 'Ready' and k.ready_on >= %(recent)s))
		order by k.priority = 'Rush' desc, k.fired_on asc""",
		{"outlet": outlet, "station": station, "recent": now - timedelta(minutes=cint(recent_minutes) or 15)},
		as_dict=True,
	)
	items = {}
	if tickets:
		for row in frappe.get_all(
			"Kitchen Order Item",
			filters={"parent": ("in", [t.name for t in tickets]), "parenttype": "Kitchen Order"},
			fields=["parent", "name", "item_name", "qty", "modifiers", "notes", "course", "status"],
			order_by="idx asc",
		):
			items.setdefault(row.parent, []).append(row)
	tables = {
		t.name: t.table_number
		for t in frappe.get_all("Dining Table", filters={"outlet": outlet}, fields=["name", "table_number"])
	}
	for t in tickets:
		t["items"] = items.get(t.name, [])
		t["table_label"] = tables.get(t.table) or ""
	return {
		"outlet": outlet,
		"now": str(now),
		"warn": cint(settings.warn_after_minutes) or 10,
		"late": cint(settings.late_after_minutes) or 15,
		"sound": cint(settings.kitchen_sound),
		"stations": [
			s
			for s in frappe.get_all(
				"Kitchen Station",
				filters={"is_active": 1},
				fields=["name", "color", "outlet"],
				order_by="name",
			)
			if s.outlet in (None, "", outlet)
		],
		"tickets": tickets,
	}


@frappe.whitelist(methods=["POST"])
def update_ticket(name: str, status: str):
	require_roles(*KITCHEN, action=_("update kitchen tickets"))
	kot = frappe.get_doc("Kitchen Order", name)
	kitchen.set_ticket_status(kot, status)
	return kot.status


@frappe.whitelist(methods=["POST"])
def toggle_ticket_item(name: str, row: str):
	"""Tick one dish of a ticket ready (or back). The last dish ticked bumps the whole ticket."""
	require_roles(*KITCHEN, action=_("update kitchen tickets"))
	kot = frappe.get_doc("Kitchen Order", name)
	if kot.status not in ("Queued", "In Progress", "Ready"):
		frappe.throw(_("This ticket is closed."))
	item = next((i for i in kot.items if i.name == row), None)
	if not item:
		frappe.throw(_("Dish not found on the ticket."))
	item.status = "Pending" if item.status == "Ready" else "Ready"
	if all(i.status == "Ready" for i in kot.items):
		kitchen.set_ticket_status(kot, "Ready")
	elif kot.status == "Ready":
		kitchen.set_ticket_status(kot, "In Progress", reset_items=False)
	else:
		if kot.status == "Queued":
			kot.status = "In Progress"
			kot.started_on = kot.started_on or now_datetime()
		kot.flags.ignore_permissions = True
		kot.save()
	return {"ticket": kot.status, "item": item.status}


# ---------------------------------------------------------------- floor plan
@frappe.whitelist()
def get_floor(outlet: str | None = None):
	require_roles(*FRONT_OF_HOUSE, action=_("view the floor plan"))
	outlet = outlet or default_outlet()
	now = now_datetime()
	tables = frappe.get_all(
		"Dining Table",
		filters={"outlet": outlet, "is_active": 1},
		fields=[
			"name",
			"table_number",
			"area",
			"seats",
			"shape",
			"status",
			"current_order",
			"occupied_since",
		],
		order_by="sort_order asc, table_number asc",
	)
	orders = {
		o.name: o
		for o in frappe.get_all(
			"Restaurant Order",
			filters={"outlet": outlet, "docstatus": 0, "status": ("in", OPEN_STATUSES)},
			fields=[
				"name",
				"order_no",
				"table",
				"covers",
				"grand_total",
				"kitchen_status",
				"status",
				"opened_on",
				"waiter",
			],
		)
	}
	soon = frappe.get_all(
		"Table Reservation",
		filters={
			"outlet": outlet,
			"status": ("in", ("Requested", "Confirmed")),
			"start_datetime": ("between", [now - timedelta(minutes=30), now + timedelta(hours=4)]),
		},
		fields=[
			"name",
			"guest_name",
			"party_size",
			"table",
			"start_datetime",
			"status",
			"phone",
			"special_requests",
		],
		order_by="start_datetime asc",
	)
	for t in tables:
		order = orders.get(t.current_order)
		t["order"] = order
		t["minutes"] = calc.minutes_between(get_datetime(t.occupied_since), now) if t.occupied_since else None
		t["next_booking"] = next((r for r in soon if r.table == t.name), None)
	return {
		"outlet": outlet,
		"outlets": frappe.get_all("Restaurant Outlet", filters={"is_active": 1}, pluck="name"),
		"now": str(now),
		"tables": tables,
		"reservations": soon,
		"takeaway": [o for o in orders.values() if not o.table],
	}


# ---------------------------------------------------------------- online booking (guests)
def _booking_settings():
	settings = get_settings()
	if not cint(settings.allow_online_reservations):
		frappe.throw(_("Online booking is not available at the moment."))
	return settings


def _bookable_outlet(outlet: str) -> str:
	if not frappe.db.get_value(
		"Restaurant Outlet", {"name": outlet, "is_active": 1, "accepts_online_reservations": 1}
	):
		frappe.throw(_("This restaurant does not take online bookings."))
	return outlet


@frappe.whitelist(allow_guest=True)
def booking_options():
	settings = _booking_settings()
	return {
		"outlets": frappe.get_all(
			"Restaurant Outlet",
			filters={"is_active": 1, "accepts_online_reservations": 1},
			fields=["name", "address", "phone"],
			order_by="name",
		),
		"max_party": cint(settings.max_online_party_size) or 8,
		"min_date": nowdate(),
		"max_date": str(add_days(nowdate(), cint(settings.max_days_ahead) or 30)),
		"terms": settings.reservation_terms,
	}


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=120, seconds=60 * 60)
def booking_slots(outlet: str, date: str, party_size: int):
	settings = _booking_settings()
	_bookable_outlet(outlet)
	party_size = cint(party_size)
	if party_size < 1 or party_size > (cint(settings.max_online_party_size) or 8):
		frappe.throw(_("For larger groups, please call us."))
	day = getdate(date)
	if day < getdate(nowdate()) or day > getdate(add_days(nowdate(), cint(settings.max_days_ahead) or 30)):
		frappe.throw(_("That date cannot be booked online."))
	return available_slots(outlet, day, party_size, online=True)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
def book_table(
	outlet: str,
	start: str,
	party_size: int,
	guest_name: str,
	phone: str,
	email: str | None = None,
	occasion: str | None = None,
	special_requests: str | None = None,
):
	settings = _booking_settings()
	_bookable_outlet(outlet)
	guest_name, phone = (guest_name or "").strip(), (phone or "").strip()
	if not guest_name or not phone:
		frappe.throw(_("Please give your name and phone number."))
	if email:
		frappe.utils.validate_email_address(email, throw=True)
	party_size = cint(party_size)
	if party_size < 1 or party_size > (cint(settings.max_online_party_size) or 8):
		frappe.throw(_("For larger groups, please call us."))
	start_dt = get_datetime(start)
	if start_dt.date() > getdate(add_days(nowdate(), cint(settings.max_days_ahead) or 30)):
		frappe.throw(_("That date cannot be booked online."))
	# a late slot of a service that runs past midnight belongs to the previous day's service
	offered = set()
	for day in {start_dt.date(), start_dt.date() - timedelta(days=1)}:
		offered |= {slot["value"] for slot in available_slots(outlet, day, party_size, online=True)}
	if start_dt.strftime("%Y-%m-%d %H:%M:%S") not in offered:
		frappe.throw(_("That time has just been taken. Please choose another."))
	doc = frappe.get_doc(
		{
			"doctype": "Table Reservation",
			"outlet": outlet,
			"source": "Online",
			"status": "Confirmed" if cint(settings.auto_confirm_online) else "Requested",
			"guest_name": guest_name[:140],
			"phone": phone[:40],
			"email": email,
			"party_size": cint(party_size),
			"occasion": occasion
			if occasion in ("Birthday", "Anniversary", "Business", "Date Night", "Other")
			else None,
			"special_requests": (special_requests or "")[:1000],
			"reservation_date": start_dt.date(),
			"reservation_time": start_dt.strftime("%H:%M:%S"),
		}
	)
	doc.flags.ignore_permissions = True
	doc.insert()
	if doc.status == "Requested":
		from resto_book.utils.notify import notify, users_with_role

		notify(
			set(users_with_role("Restaurant Manager")) | set(users_with_role("Restaurant Cashier")),
			_("New online booking to confirm: {0}, {1} guests").format(guest_name, party_size),
			doctype=doc.doctype,
			name=doc.name,
		)
	return {
		"reference": doc.name,
		"status": doc.status,
		"when": frappe.format(doc.start_datetime, "Datetime"),
		"manage_url": get_url(f"/reservation?token={doc.manage_token}"),
	}


def _by_token(token: str):
	name = (
		frappe.db.get_value("Table Reservation", {"manage_token": token}, "name")
		if token and len(token) >= 20
		else None
	)
	if not name:
		frappe.throw(_("Booking not found."), frappe.DoesNotExistError)
	return frappe.get_doc("Table Reservation", name)


@frappe.whitelist(allow_guest=True)
@rate_limit(limit=60, seconds=60 * 60)
def get_booking(token: str):
	doc = _by_token(token)
	return {
		"reference": doc.name,
		"outlet": doc.outlet,
		"guest_name": doc.guest_name,
		"party_size": doc.party_size,
		"when": frappe.format(doc.start_datetime, "Datetime"),
		"status": doc.status,
		"can_cancel": doc.status in ("Requested", "Confirmed")
		and get_datetime(doc.start_datetime) > now_datetime(),
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=10, seconds=60 * 60)
def cancel_my_booking(token: str, reason: str | None = None):
	doc = _by_token(token)
	if doc.status not in ("Requested", "Confirmed") or get_datetime(doc.start_datetime) <= now_datetime():
		frappe.throw(_("This booking can no longer be cancelled online. Please call us."))
	doc.cancellation_reason = (reason or _("Cancelled by the guest online"))[:500]
	doc.flags.ignore_permissions = True
	doc.set_status("Cancelled")
	return doc.status
