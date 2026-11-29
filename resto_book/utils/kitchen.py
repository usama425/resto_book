"""Kitchen tickets (KOTs).

Sending an order fires only what the kitchen has not seen yet, split by station. Quantities taken off after
sending go out as VOID tickets, so the kitchen is never left cooking a cancelled dish. Ticket status
(Queued → In Progress → Ready → Served) flows back to the order lines, the order and the waiter, and every
change is broadcast to the kitchen screens and floor plan in real time.
"""

from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

from resto_book.utils import calculations as calc
from resto_book.utils.notify import broadcast, notify
from resto_book.utils.orders import OPEN_STATUSES, next_number, table_label
from resto_book.utils.settings import get_settings

ORDER_STATUS_FOR_KITCHEN = {
	"Not Sent": "Open",
	"In Kitchen": "In Kitchen",
	"Ready": "Ready",
	"Served": "Served",
}


def send_to_kitchen(order) -> list[str]:
	"""Create tickets for unsent quantities (and void tickets for reductions). Returns the ticket names."""
	if order.docstatus != 0 or order.status not in OPEN_STATUSES:
		frappe.throw(_("Only open orders can be sent to the kitchen."))
	rows = {r.name: r for r in order.items}
	deltas = calc.kitchen_deltas(
		[
			{"row": r.name, "station": r.kitchen_station or "", "qty": r.qty, "sent_qty": r.sent_qty}
			for r in order.items
		]
	)
	if not deltas["fire"] and not deltas["void"]:
		frappe.msgprint(_("Everything on this order is already with the kitchen."), alert=True)
		return []
	now = now_datetime()
	created = []
	for kot_type, groups in (("New", deltas["fire"]), ("Void", deltas["void"])):
		for station, items in sorted(groups.items()):
			kot = frappe.new_doc("Kitchen Order")
			kot.update(
				{
					"outlet": order.outlet,
					"kitchen_station": station or None,
					"restaurant_order": order.name,
					"kot_type": kot_type,
					"status": "Queued",
					"order_type": order.order_type,
					"table": order.table,
					"covers": order.covers,
					"waiter": order.waiter,
					"business_date": order.business_date,
					"fired_on": now,
					"notes": order.notes if kot_type == "New" else _("VOID: stop these dishes"),
					"kot_no": next_number("Kitchen Order", "kot_no", order.outlet, order.business_date),
				}
			)
			for row_name, qty in items:
				row = rows[row_name]
				kot.append(
					"items",
					{
						"order_item": row_name,
						"menu_item": row.menu_item,
						"item_name": row.item_name or row.menu_item,
						"qty": qty,
						"modifiers": row.modifiers,
						"notes": row.void_reason if kot_type == "Void" else row.notes,
						"course": row.course,
					},
				)
			kot.flags.ignore_permissions = True
			kot.flags.from_order = True
			kot.insert()
			created.append(kot.name)
	for row in order.items:
		if flt(row.qty) != flt(row.sent_qty):
			values = {"sent_qty": flt(row.qty)}
			if flt(row.qty) > flt(row.sent_qty):
				values["kot_status"] = "Sent"
			frappe.db.set_value("Restaurant Order Item", row.name, values, update_modified=False)
			row.update(values)
	if not order.first_sent_on:
		order.db_set("first_sent_on", now, update_modified=False)
	sync_order(order.name)
	for name in created:
		publish(frappe.get_doc("Kitchen Order", name), "new")
	return created


def sync_order(order_name: str):
	"""Kitchen status of each line and of the order, from its tickets."""
	statuses = defaultdict(list)
	for row in frappe.db.sql(
		"""select i.order_item, k.status from `tabKitchen Order Item` i
		join `tabKitchen Order` k on k.name = i.parent
		where k.restaurant_order = %s and k.kot_type != 'Void' and k.status != 'Cancelled'""",
		order_name,
		as_dict=True,
	):
		statuses[row.order_item].append(row.status)
	line_status = []
	for row in frappe.get_all(
		"Restaurant Order Item",
		filters={"parent": order_name, "parenttype": "Restaurant Order"},
		fields=["name", "sent_qty", "qty", "kot_status"],
	):
		if flt(row.sent_qty) <= 0 or flt(row.qty) <= 0:
			status = "Not Sent" if flt(row.sent_qty) <= 0 else row.kot_status
		else:
			found = statuses.get(row.name) or []
			if found and all(s == "Served" for s in found):
				status = "Served"
			elif found and all(s in ("Ready", "Served") for s in found):
				status = "Ready"
			else:
				status = "Sent"
		if status != row.kot_status:
			frappe.db.set_value(
				"Restaurant Order Item", row.name, "kot_status", status, update_modified=False
			)
		if flt(row.qty) > 0:
			line_status.append(status)
	kitchen = calc.order_kitchen_status(line_status)
	order = frappe.db.get_value(
		"Restaurant Order", order_name, ["docstatus", "status", "table"], as_dict=True
	)
	values = {"kitchen_status": kitchen}
	if order.docstatus == 0 and order.status in OPEN_STATUSES:
		values["status"] = ORDER_STATUS_FOR_KITCHEN[kitchen]
	frappe.db.set_value("Restaurant Order", order_name, values, update_modified=False)
	broadcast("resto_table_update", {"table": order.table, "order": order_name, "kitchen_status": kitchen})


def set_ticket_status(kot, status: str, reset_items: bool = True):
	"""Move a ticket on (start, ready, served) or back (recall). A recall from the screen sends every dish
	back to pending; un-ticking one dish (reset_items=False) only reopens the ticket."""
	if not calc.can_transition(calc.KOT_FLOW, kot.status, status):
		frappe.throw(_("A ticket cannot go from {0} to {1}.").format(_(kot.status), _(status)))
	now = now_datetime()
	settings = get_settings()
	if status == "In Progress":
		kot.started_on = kot.started_on or now
		if kot.status == "Ready":  # recalled
			kot.ready_on = None
			kot.prep_minutes = 0
			kot.is_late = 0
			if reset_items:
				for item in kot.items:
					item.status = "Pending"
	elif status == "Ready":
		kot.ready_on = now
		kot.prep_minutes = calc.minutes_between(kot.fired_on, now)
		kot.is_late = int(kot.prep_minutes >= (cint(settings.late_after_minutes) or 15))
		for item in kot.items:
			item.status = "Ready"
	elif status == "Served":
		kot.served_on = now
		kot.ready_on = kot.ready_on or now
	kot.status = status
	kot.flags.ignore_permissions = True
	kot.save()


def publish(kot, event: str = "update"):
	broadcast(
		"resto_kitchen_update",
		{
			"event": event,
			"kot": kot.name,
			"outlet": kot.outlet,
			"station": kot.kitchen_station,
			"status": kot.status,
			"kot_type": kot.kot_type,
			"order": kot.restaurant_order,
			"table": table_label(kot.table),
		},
	)


def notify_ready(kot):
	if not kot.waiter or kot.kot_type == "Void":
		return
	where = _("Table {0}").format(table_label(kot.table)) if kot.table else _(kot.order_type or "Order")
	notify(
		[kot.waiter],
		_("{0}: {1} ready ({2})").format(where, kot.kitchen_station or _("kitchen"), kot.name),
		doctype="Restaurant Order",
		name=kot.restaurant_order,
	)


def close_tickets(order_name: str):
	"""The bill is paid: anything still on the screens for this order is served. Tickets the kitchen never
	bumped are closed without prep times, so they do not distort kitchen performance figures."""
	now = now_datetime()
	for name in frappe.get_all(
		"Kitchen Order",
		filters={"restaurant_order": order_name, "status": ("in", ("Queued", "In Progress", "Ready"))},
		pluck="name",
	):
		kot = frappe.get_doc("Kitchen Order", name)
		kot.status = "Served"
		kot.served_on = now
		for item in kot.items:
			item.status = "Ready"
		kot.flags.ignore_permissions = True
		kot.flags.auto_closed = True
		kot.save()


def cancel_open_tickets(order_name: str):
	"""An order was voided or refunded: dishes still waiting in the kitchen are taken off the screens
	(void tickets stay until the kitchen acknowledges them)."""
	for name in frappe.get_all(
		"Kitchen Order",
		filters={
			"restaurant_order": order_name,
			"status": ("in", ("Queued", "In Progress")),
			"kot_type": "New",
		},
		pluck="name",
	):
		kot = frappe.get_doc("Kitchen Order", name)
		kot.status = "Cancelled"
		kot.flags.ignore_permissions = True
		kot.save()
