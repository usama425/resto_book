"""Restaurant maths.

Pure Python (no Frappe imports), so every rule can be unit tested without a site: bill totals with
discounts, service charge, inclusive or exclusive tax and rounding; payments and change; kitchen
tickets and timing; recipe costing with prep recipes; ingredient consumption; moving-average stock
valuation; table availability for reservations; the cash count; and menu engineering.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

ORDER_FLOW = {
	"Open": ("In Kitchen", "Ready", "Served", "Paid", "Cancelled"),
	"In Kitchen": ("Open", "Ready", "Served", "Paid", "Cancelled"),
	"Ready": ("In Kitchen", "Served", "Paid", "Cancelled"),
	"Served": ("In Kitchen", "Ready", "Paid", "Cancelled"),
	"Paid": ("Cancelled",),
	"Cancelled": (),
}

RESERVATION_FLOW = {
	"Requested": ("Confirmed", "Cancelled"),
	"Confirmed": ("Seated", "Cancelled", "No Show"),
	"Seated": ("Completed",),
	"Completed": (),
	"Cancelled": (),
	"No Show": ("Seated",),
}

KOT_FLOW = {
	"Queued": ("In Progress", "Ready", "Cancelled"),
	"In Progress": ("Queued", "Ready", "Cancelled"),
	"Ready": ("In Progress", "Served"),
	"Served": ("Ready",),
	"Cancelled": (),
}


# ---------------------------------------------------------------- basics
def money(value, precision: int = 2) -> float:
	"""Round half up (not banker's rounding), as on a till."""
	quantum = Decimal(1).scaleb(-precision)
	return float(Decimal(str(value or 0)).quantize(quantum, rounding=ROUND_HALF_UP))


def pct(part, whole) -> float:
	return float(part or 0) / float(whole) * 100 if whole else 0.0


def can_transition(flow: dict, current: str, new: str) -> bool:
	return current == new or new in flow.get(current, ())


def round_to_increment(value, increment) -> float:
	"""Cash rounding, e.g. to the nearest 0.05 or 1."""
	increment = Decimal(str(increment or 0))
	if increment <= 0:
		return money(value)
	steps = (Decimal(str(value or 0)) / increment).quantize(Decimal(1), rounding=ROUND_HALF_UP)
	return money(steps * increment)


def business_date(moment: datetime, cutoff: time | None = None) -> date:
	"""Sales before the cutoff (e.g. 04:00) belong to the previous business day."""
	if cutoff and moment.time() < cutoff:
		return (moment - timedelta(days=1)).date()
	return moment.date()


def minutes_between(start: datetime | None, end: datetime | None) -> float:
	if not (start and end):
		return 0.0
	return round((end - start).total_seconds() / 60, 1)


# ---------------------------------------------------------------- bills
def line_amount(qty, rate, modifier_amount=0) -> float:
	return money(float(qty or 0) * (float(rate or 0) + float(modifier_amount or 0)))


def order_totals(
	lines: Iterable[dict],
	*,
	discount_type: str = "Percent",
	discount_value=0,
	service_charge_percent=0,
	apply_service_charge: bool = False,
	tax_rate=0,
	prices_include_tax: bool = True,
	round_to=0,
) -> dict:
	"""Bill totals.

	lines: {qty, rate, modifier_amount}. The discount comes off the items; service charge is added on the
	discounted items; tax is either contained in the prices (inclusive) or added on top; the total is then
	rounded to the cash increment.
	"""
	items_total = money(
		sum(line_amount(l.get("qty"), l.get("rate"), l.get("modifier_amount")) for l in lines)
	)
	value = max(float(discount_value or 0), 0)
	if discount_type == "Amount":
		discount = min(value, items_total)
	else:
		discount = items_total * min(value, 100) / 100
	discount = money(discount)
	subtotal = money(items_total - discount)
	service = money(subtotal * float(service_charge_percent or 0) / 100) if apply_service_charge else 0.0
	base = subtotal + service
	rate = float(tax_rate or 0)
	if prices_include_tax:
		tax = money(base * rate / (100 + rate)) if rate else 0.0
		total = money(base)
	else:
		tax = money(base * rate / 100)
		total = money(base + tax)
	rounded = round_to_increment(total, round_to)
	return {
		"items_total": items_total,
		"discount_amount": discount,
		"service_charge": service,
		"tax_amount": tax,
		"rounding_adjustment": money(rounded - total),
		"grand_total": rounded,
		"net_sales": money(total - tax),
	}


def settle_payments(grand_total, tip, payments: list[dict]) -> dict:
	"""Fill blank payment amounts with what is still due, work out change on cash, and the outstanding.

	payments: {amount (None = pay the rest), tendered, is_cash}. Change is only ever given on cash.
	Amounts include the tip.
	"""
	due = money(float(grand_total or 0) + float(tip or 0))
	paid = 0.0
	change_total = 0.0
	out = []
	for p in payments:
		amount = p.get("amount")
		tendered = float(p.get("tendered") or 0)
		if amount in (None, "") or float(amount or 0) == 0:
			remaining = max(due - paid, 0)
			amount = min(remaining, tendered) if p.get("is_cash") and tendered else remaining
		amount = money(amount)
		change = money(max(tendered - amount, 0)) if p.get("is_cash") else 0.0
		paid = money(paid + amount)
		change_total = money(change_total + change)
		out.append({**p, "amount": amount, "change": change})
	return {
		"payments": out,
		"paid_amount": paid,
		"change_amount": change_total,
		"outstanding_amount": money(max(due - paid, 0)),
		"overpaid": money(max(paid - due, 0)),
	}


def channel_price(base_price, markup_percent=0, override=None) -> float:
	if override not in (None, "") and float(override) > 0:
		return money(override)
	return money(float(base_price or 0) * (1 + float(markup_percent or 0) / 100))


def validate_modifier_choice(groups: dict, chosen: dict) -> list[str]:
	"""Problems with a set of modifier choices.

	groups: {group: {"min": int, "max": int, "options": set}}; chosen: {group: [option, ...]}
	"""
	problems = []
	for group, rule in groups.items():
		picked = chosen.get(group) or []
		unknown = [o for o in picked if o not in rule["options"]]
		if unknown:
			problems.append(f"{group}: unknown option {', '.join(unknown)}")
		if len(picked) < int(rule.get("min") or 0):
			problems.append(f"{group}: choose at least {rule['min']}")
		if int(rule.get("max") or 0) and len(picked) > int(rule["max"]):
			problems.append(f"{group}: choose at most {rule['max']}")
	for group in chosen:
		if group not in groups:
			problems.append(f"{group} is not offered for this dish")
	return problems


# ---------------------------------------------------------------- kitchen
def kitchen_deltas(lines: Iterable[dict]) -> dict:
	"""What to send to the kitchen now: new quantities to fire and quantities to void, per station.

	lines: {row, station, qty, sent_qty}. Returns {"fire": {station: [(row, qty)]}, "void": {...}}.
	"""
	fire, void = defaultdict(list), defaultdict(list)
	for line in lines:
		delta = round(float(line.get("qty") or 0) - float(line.get("sent_qty") or 0), 6)
		station = line.get("station") or ""
		if delta > 0:
			fire[station].append((line["row"], delta))
		elif delta < 0:
			void[station].append((line["row"], -delta))
	return {"fire": dict(fire), "void": dict(void)}


def ticket_state(fired_on: datetime, now: datetime, warn_minutes=10, late_minutes=15) -> dict:
	elapsed = minutes_between(fired_on, now)
	state = (
		"late"
		if elapsed >= float(late_minutes or 0)
		else "warn"
		if elapsed >= float(warn_minutes or 0)
		else "ok"
	)
	return {"elapsed": elapsed, "state": state}


def order_kitchen_status(line_statuses: Iterable[str]) -> str:
	"""Order-level kitchen status from its lines' statuses (lines not sent yet are ignored)."""
	sent = [s for s in line_statuses if s and s != "Not Sent"]
	if not sent:
		return "Not Sent"
	if all(s == "Served" for s in sent):
		return "Served"
	if all(s in ("Ready", "Served") for s in sent):
		return "Ready"
	return "In Kitchen"


# ---------------------------------------------------------------- recipes and stock
class RecipeCycleError(ValueError):
	pass


def gross_qty(net_qty, waste_percent=0) -> float:
	"""Quantity to issue so `net_qty` is left after trimming or cooking loss."""
	waste = min(max(float(waste_percent or 0), 0), 95)
	return float(net_qty or 0) / (1 - waste / 100)


def explode_recipe(name: str, quantity: float, recipes: dict, _path: tuple = ()) -> dict:
	"""Ingredients (in recipe units) needed for `quantity` yield units of a recipe, through prep recipes.

	recipes: {name: {"yield_qty": float, "lines": [{"ingredient"|"sub_recipe", "qty", "waste_percent"}]}}
	"""
	if name in _path:
		raise RecipeCycleError(" → ".join((*_path, name)))
	recipe = recipes.get(name)
	if not recipe:
		return {}
	factor = float(quantity or 0) / (float(recipe.get("yield_qty") or 1) or 1)
	need = defaultdict(float)
	for line in recipe.get("lines") or []:
		qty = gross_qty(line.get("qty"), line.get("waste_percent")) * factor
		if line.get("sub_recipe"):
			for ingredient, sub_qty in explode_recipe(
				line["sub_recipe"], qty, recipes, (*_path, name)
			).items():
				need[ingredient] += sub_qty
		elif line.get("ingredient"):
			need[line["ingredient"]] += qty
	return dict(need)


def recipe_cost(name: str, recipes: dict, unit_costs: dict) -> dict:
	"""Batch cost and cost per yield unit. unit_costs: {ingredient: cost per recipe unit}."""
	recipe = recipes.get(name) or {}
	need = explode_recipe(name, float(recipe.get("yield_qty") or 1), recipes)
	total = sum(qty * float(unit_costs.get(ingredient) or 0) for ingredient, qty in need.items())
	yield_qty = float(recipe.get("yield_qty") or 1) or 1
	return {"total_cost": money(total, 4), "cost_per_unit": money(total / yield_qty, 4)}


def line_costs(recipe: dict, recipes: dict, unit_costs: dict) -> list[dict]:
	"""Gross quantity and cost of each line of one recipe (prep lines at their cost per yield unit)."""
	out = []
	for line in recipe.get("lines") or []:
		qty = gross_qty(line.get("qty"), line.get("waste_percent"))
		if line.get("sub_recipe"):
			unit_cost = recipe_cost(line["sub_recipe"], recipes, unit_costs)["cost_per_unit"]
		else:
			unit_cost = float(unit_costs.get(line.get("ingredient")) or 0)
		out.append(
			{"gross_qty": round(qty, 4), "unit_cost": money(unit_cost, 4), "cost": money(qty * unit_cost, 4)}
		)
	return out


def net_price(price, tax_rate=0, prices_include_tax=True) -> float:
	rate = float(tax_rate or 0)
	return float(price or 0) / (1 + rate / 100) if prices_include_tax and rate else float(price or 0)


def food_cost_figures(cost, price, target_percent=30, tax_rate=0, prices_include_tax=True) -> dict:
	"""Food cost % of the price before tax, margin, and the price that would hit the target food cost."""
	net = net_price(price, tax_rate, prices_include_tax)
	suggested_net = float(cost or 0) / (float(target_percent) / 100) if target_percent else 0.0
	suggested = suggested_net * (1 + float(tax_rate or 0) / 100) if prices_include_tax else suggested_net
	return {
		"food_cost_percent": round(pct(cost, net), 2),
		"gross_margin": money(net - float(cost or 0)),
		"suggested_price": money(suggested),
	}


def to_stock_units(recipe_qty, recipe_units_per_stock_unit) -> float:
	factor = float(recipe_units_per_stock_unit or 1) or 1
	return float(recipe_qty or 0) / factor


def moving_average(current_qty, current_rate, in_qty, in_rate) -> float:
	"""Valuation rate after receiving stock. Negative or empty stock takes the new purchase rate."""
	current_qty, in_qty = float(current_qty or 0), float(in_qty or 0)
	if current_qty <= 0 or current_qty + in_qty <= 0:
		return float(in_rate or 0)
	return (current_qty * float(current_rate or 0) + in_qty * float(in_rate or 0)) / (current_qty + in_qty)


def reverse_average(current_qty, current_rate, out_qty, out_rate) -> float:
	"""Valuation rate after a purchase is cancelled (its value leaves at its own rate)."""
	current_qty, out_qty = float(current_qty or 0), float(out_qty or 0)
	remaining = current_qty - out_qty
	if remaining <= 0:
		return float(current_rate or 0)
	value = current_qty * float(current_rate or 0) - out_qty * float(out_rate or 0)
	return max(value / remaining, 0.0)


def stock_status(qty, reorder_level=0) -> str:
	qty = float(qty or 0)
	if qty <= 0:
		return "Out"
	if reorder_level and qty <= float(reorder_level):
		return "Low"
	return "OK"


# ---------------------------------------------------------------- reservations
def opening_windows(day: date, hours: Iterable[dict]) -> list[tuple[datetime, datetime]]:
	"""Service windows starting on `day`. Hours: {weekday, opens_at, closes_at}; a closing time earlier
	than the opening time runs past midnight."""
	weekday = WEEKDAYS[day.weekday()]
	windows = []
	for row in hours:
		if row.get("weekday") != weekday or row.get("opens_at") is None or row.get("closes_at") is None:
			continue
		start = datetime.combine(day, _as_time(row["opens_at"]))
		end = datetime.combine(day, _as_time(row["closes_at"]))
		if end <= start:
			end += timedelta(days=1)
		windows.append((start, end))
	return sorted(windows)


def _as_time(value) -> time:
	if isinstance(value, time):
		return value
	if isinstance(value, timedelta):  # MariaDB returns TIME columns as timedelta
		seconds = int(value.total_seconds()) % 86400
		return time(seconds // 3600, seconds % 3600 // 60, seconds % 60)
	parts = [int(float(p)) for p in str(value).split(":")]
	return time(*[*parts, 0, 0][:3])


def overlaps(
	a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime, buffer_minutes=0
) -> bool:
	"""True if two bookings collide, keeping `buffer_minutes` between them to reset the table."""
	buffer = timedelta(minutes=float(buffer_minutes or 0))
	return a_start < b_end + buffer and b_start < a_end + buffer


def pick_table(
	tables: Iterable[dict],
	party_size: int,
	start: datetime,
	end: datetime,
	bookings: Iterable[dict],
	buffer_minutes=0,
):
	"""Best free table: the smallest that seats the party (ties by display order).

	tables: {name, seats, min_party, sort_order}; bookings: {table, start, end}
	"""
	busy = defaultdict(list)
	for b in bookings:
		busy[b["table"]].append((b["start"], b["end"]))
	fits = [
		t
		for t in tables
		if int(t.get("seats") or 0) >= int(party_size) and int(t.get("min_party") or 1) <= int(party_size)
	]
	for table in sorted(
		fits, key=lambda t: (int(t.get("seats") or 0), int(t.get("sort_order") or 0), t["name"])
	):
		if not any(overlaps(start, end, s, e, buffer_minutes) for s, e in busy[table["name"]]):
			return table["name"]
	return None


def available_slots(
	windows: list[tuple[datetime, datetime]],
	*,
	slot_minutes: int,
	duration_minutes: int,
	tables: list[dict],
	bookings: list[dict],
	party_size: int,
	buffer_minutes=0,
	earliest: datetime | None = None,
) -> list[datetime]:
	"""Start times a party can book: every slot in the service windows that ends before closing,
	is not earlier than `earliest` (now + notice) and has a free table."""
	slots = []
	step = timedelta(minutes=max(int(slot_minutes or 30), 5))
	duration = timedelta(minutes=int(duration_minutes or 90))
	for start, close in windows:
		cursor = start
		while cursor + duration <= close:
			if (earliest is None or cursor >= earliest) and pick_table(
				tables, party_size, cursor, cursor + duration, bookings, buffer_minutes
			):
				slots.append(cursor)
			cursor += step
	return slots


# ---------------------------------------------------------------- day closing
def denomination_total(rows: Iterable[dict]) -> float:
	return money(sum(float(r.get("denomination") or 0) * int(r.get("count") or 0) for r in rows))


def cash_position(opening_float, cash_taken, payouts) -> dict:
	"""Expected cash in the drawer: the float, plus cash taken (net of change), less cash paid out."""
	total_payouts = money(sum(float(p or 0) for p in payouts))
	return {
		"total_payouts": total_payouts,
		"expected_cash": money(float(opening_float or 0) + float(cash_taken or 0) - total_payouts),
	}


# ---------------------------------------------------------------- menu engineering
def menu_engineering(items: list[dict]) -> list[dict]:
	"""Kasavana & Smith menu engineering.

	items: {name, qty, contribution} where contribution is the margin per portion. Popularity is high when a
	dish sells at least 70% of an equal share; profitability is high when its margin is at least the
	sales-weighted average margin.
	"""
	total_qty = sum(float(i.get("qty") or 0) for i in items)
	if not items or total_qty <= 0:
		return [{**i, "mix_percent": 0.0, "classification": "Dog"} for i in items]
	popularity_threshold = 0.7 / len(items) * 100
	average_cm = sum(float(i.get("qty") or 0) * float(i.get("contribution") or 0) for i in items) / total_qty
	out = []
	for i in items:
		mix = pct(i.get("qty"), total_qty)
		popular = mix >= popularity_threshold
		profitable = float(i.get("contribution") or 0) >= average_cm
		label = {
			(True, True): "Star",
			(True, False): "Plowhorse",
			(False, True): "Puzzle",
			(False, False): "Dog",
		}[(popular, profitable)]
		out.append({**i, "mix_percent": round(mix, 2), "classification": label})
	return out
