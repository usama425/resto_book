"""Pure-logic tests: no database needed."""

from datetime import date, datetime, time, timedelta
from typing import ClassVar

try:
	from frappe.tests import UnitTestCase
except ImportError:  # Frappe 14 and 15
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from resto_book.utils.calculations import (
	KOT_FLOW,
	RESERVATION_FLOW,
	RecipeCycleError,
	available_slots,
	business_date,
	can_transition,
	cash_position,
	channel_price,
	denomination_total,
	explode_recipe,
	food_cost_figures,
	gross_qty,
	kitchen_deltas,
	line_amount,
	line_costs,
	menu_engineering,
	minutes_between,
	moving_average,
	net_price,
	opening_windows,
	order_kitchen_status,
	order_totals,
	overlaps,
	pick_table,
	recipe_cost,
	reverse_average,
	round_to_increment,
	settle_payments,
	stock_status,
	ticket_state,
	to_stock_units,
	validate_modifier_choice,
)

LINES = [{"qty": 2, "rate": 12, "modifier_amount": 1.5}, {"qty": 1, "rate": 9.5}]  # 27 + 9.5 = 36.5


class TestBills(UnitTestCase):
	def test_inclusive_tax_with_service_and_discount(self):
		t = order_totals(
			LINES,
			discount_type="Percent",
			discount_value=10,
			service_charge_percent=10,
			apply_service_charge=True,
			tax_rate=5,
			prices_include_tax=True,
		)
		self.assertEqual(t["items_total"], 36.5)
		self.assertEqual(t["discount_amount"], 3.65)
		self.assertEqual(t["service_charge"], 3.29)  # 10% of 32.85
		self.assertEqual(t["grand_total"], 36.14)
		self.assertEqual(t["tax_amount"], 1.72)  # 36.14 x 5/105
		self.assertEqual(t["net_sales"], 34.42)

	def test_exclusive_tax_and_cash_rounding(self):
		t = order_totals(LINES, tax_rate=10, prices_include_tax=False, round_to=0.05)
		self.assertEqual(t["tax_amount"], 3.65)
		self.assertEqual(t["grand_total"], 40.15)
		self.assertEqual(t["rounding_adjustment"], 0)
		t = order_totals([{"qty": 1, "rate": 10.02}], round_to=0.05)
		self.assertEqual(t["grand_total"], 10.0)
		self.assertEqual(t["rounding_adjustment"], -0.02)

	def test_amount_discount_never_exceeds_the_bill(self):
		t = order_totals(LINES, discount_type="Amount", discount_value=100)
		self.assertEqual(t["discount_amount"], 36.5)
		self.assertEqual(t["grand_total"], 0)

	def test_round_to_increment(self):
		self.assertEqual(round_to_increment(12.37, 0.25), 12.25)
		self.assertEqual(round_to_increment(12.38, 0.25), 12.5)
		self.assertEqual(round_to_increment(12.5, 1), 13)
		self.assertEqual(round_to_increment(12.345, 0), 12.35)

	def test_split_payment_with_cash_change(self):
		result = settle_payments(
			83.0,
			2.0,
			[
				{"amount": 50, "is_cash": False},
				{"amount": None, "tendered": 50, "is_cash": True},
			],
		)
		self.assertEqual(result["payments"][1]["amount"], 35)
		self.assertEqual(result["payments"][1]["change"], 15)
		self.assertEqual(result["paid_amount"], 85)
		self.assertEqual(result["outstanding_amount"], 0)
		self.assertEqual(result["change_amount"], 15)

	def test_blank_card_payment_pays_the_rest(self):
		result = settle_payments(40, 0, [{"amount": 0, "is_cash": False}])
		self.assertEqual(result["payments"][0]["amount"], 40)
		short = settle_payments(40, 0, [{"amount": None, "tendered": 20, "is_cash": True}])
		self.assertEqual(short["outstanding_amount"], 20)

	def test_channel_price(self):
		self.assertEqual(channel_price(10, 15), 11.5)
		self.assertEqual(channel_price(10, 15, override=12.75), 12.75)
		self.assertEqual(channel_price(10, 0), 10)

	def test_modifier_rules(self):
		groups = {
			"Doneness": {"min": 1, "max": 1, "options": {"Rare", "Medium", "Well Done"}},
			"Extras": {"min": 0, "max": 0, "options": {"Cheese", "Bacon"}},
		}
		self.assertEqual(
			validate_modifier_choice(groups, {"Doneness": ["Medium"], "Extras": ["Cheese", "Bacon"]}), []
		)
		self.assertTrue(validate_modifier_choice(groups, {"Extras": ["Cheese"]}))  # doneness missing
		self.assertTrue(validate_modifier_choice(groups, {"Doneness": ["Rare", "Medium"]}))  # too many
		self.assertTrue(validate_modifier_choice(groups, {"Doneness": ["Blue"]}))  # unknown option
		self.assertTrue(
			validate_modifier_choice(groups, {"Doneness": ["Rare"], "Sauce": ["Pepper"]})
		)  # not offered


class TestKitchen(UnitTestCase):
	def test_only_new_quantities_are_fired(self):
		deltas = kitchen_deltas(
			[
				{"row": "a", "station": "Grill", "qty": 2, "sent_qty": 0},
				{"row": "b", "station": "Grill", "qty": 3, "sent_qty": 1},
				{"row": "c", "station": "Bar", "qty": 1, "sent_qty": 1},
				{"row": "d", "station": "Cold", "qty": 0, "sent_qty": 2},
			]
		)
		self.assertEqual(deltas["fire"], {"Grill": [("a", 2), ("b", 2)]})
		self.assertEqual(deltas["void"], {"Cold": [("d", 2)]})

	def test_ticket_ageing(self):
		fired = datetime(2026, 11, 5, 19, 0)
		self.assertEqual(ticket_state(fired, fired + timedelta(minutes=5))["state"], "ok")
		self.assertEqual(ticket_state(fired, fired + timedelta(minutes=11))["state"], "warn")
		self.assertEqual(ticket_state(fired, fired + timedelta(minutes=16))["state"], "late")

	def test_order_kitchen_status(self):
		self.assertEqual(order_kitchen_status(["Not Sent", "Not Sent"]), "Not Sent")
		self.assertEqual(order_kitchen_status(["Sent", "Ready"]), "In Kitchen")
		self.assertEqual(order_kitchen_status(["Ready", "Served", "Not Sent"]), "Ready")
		self.assertEqual(order_kitchen_status(["Served", "Served"]), "Served")

	def test_flows(self):
		self.assertTrue(can_transition(KOT_FLOW, "Queued", "Ready"))
		self.assertTrue(can_transition(KOT_FLOW, "Ready", "In Progress"))  # recall
		self.assertFalse(can_transition(KOT_FLOW, "Cancelled", "Ready"))
		self.assertTrue(can_transition(RESERVATION_FLOW, "No Show", "Seated"))
		self.assertFalse(can_transition(RESERVATION_FLOW, "Completed", "Seated"))


RECIPES = {
	"Tomato Sauce": {
		"yield_qty": 2,
		"lines": [
			{"ingredient": "Tomatoes", "qty": 2000, "waste_percent": 10},
			{"ingredient": "Olive Oil", "qty": 60},
		],
	},
	"Margherita": {
		"yield_qty": 1,
		"lines": [
			{"ingredient": "Dough", "qty": 1},
			{"sub_recipe": "Tomato Sauce", "qty": 0.1},
			{"ingredient": "Mozzarella", "qty": 120},
		],
	},
}
UNIT_COSTS = {"Tomatoes": 0.0025, "Olive Oil": 0.009, "Dough": 0.6, "Mozzarella": 0.011}  # per g / ml / piece


class TestRecipes(UnitTestCase):
	def test_gross_quantity(self):
		self.assertAlmostEqual(gross_qty(900, 10), 1000)
		self.assertEqual(gross_qty(100, 0), 100)

	def test_explode_through_prep_recipe(self):
		need = explode_recipe("Margherita", 10, RECIPES)
		self.assertAlmostEqual(need["Dough"], 10)
		self.assertAlmostEqual(need["Mozzarella"], 1200)
		# 10 pizzas x 0.1 L sauce = 1 L = half a 2 L batch: 2000 g tomatoes gross 2222.2 g / 2
		self.assertAlmostEqual(need["Tomatoes"], 1111.111, places=2)
		self.assertAlmostEqual(need["Olive Oil"], 30)

	def test_costs(self):
		sauce = recipe_cost("Tomato Sauce", RECIPES, UNIT_COSTS)
		self.assertAlmostEqual(sauce["total_cost"], 2222.2222 * 0.0025 + 60 * 0.009, places=3)
		pizza = recipe_cost("Margherita", RECIPES, UNIT_COSTS)
		self.assertAlmostEqual(pizza["cost_per_unit"], 0.6 + 1.32 + sauce["cost_per_unit"] * 0.1, places=3)
		lines = line_costs(RECIPES["Margherita"], RECIPES, UNIT_COSTS)
		self.assertAlmostEqual(sum(l["cost"] for l in lines), pizza["cost_per_unit"], places=3)

	def test_cycles_are_refused(self):
		looped = {
			**RECIPES,
			"Tomato Sauce": {"yield_qty": 1, "lines": [{"sub_recipe": "Margherita", "qty": 1}]},
		}
		with self.assertRaises(RecipeCycleError):
			explode_recipe("Margherita", 1, looped)

	def test_food_cost_and_suggested_price(self):
		f = food_cost_figures(3.0, 12.6, target_percent=25, tax_rate=5, prices_include_tax=True)
		self.assertEqual(f["food_cost_percent"], 25.0)  # 3 / 12.00 net
		self.assertEqual(f["gross_margin"], 9.0)
		self.assertEqual(f["suggested_price"], 12.6)


class TestStock(UnitTestCase):
	def test_moving_average(self):
		self.assertAlmostEqual(moving_average(10, 5, 10, 7), 6)
		self.assertEqual(moving_average(0, 5, 10, 7), 7)
		self.assertEqual(moving_average(-3, 5, 10, 7), 7)  # negative theoretical stock takes the new price

	def test_cancelled_purchase_leaves_the_average(self):
		rate = moving_average(10, 5, 10, 7)
		self.assertAlmostEqual(reverse_average(20, rate, 10, 7), 5)
		self.assertEqual(reverse_average(10, 6, 10, 7), 6)

	def test_stock_status(self):
		self.assertEqual(stock_status(0, 5), "Out")
		self.assertEqual(stock_status(4, 5), "Low")
		self.assertEqual(stock_status(6, 5), "OK")
		self.assertEqual(stock_status(1, 0), "OK")


class TestReservations(UnitTestCase):
	HOURS: ClassVar[list[dict]] = [
		{"weekday": "Friday", "opens_at": "18:00:00", "closes_at": "01:00:00"},
		{"weekday": "Thursday", "opens_at": timedelta(hours=12), "closes_at": timedelta(hours=15)},
	]
	TABLES: ClassVar[list[dict]] = [
		{"name": "T2", "seats": 2, "min_party": 1, "sort_order": 1},
		{"name": "T4", "seats": 4, "min_party": 1, "sort_order": 2},
		{"name": "T6", "seats": 6, "min_party": 3, "sort_order": 3},
	]

	def test_windows_run_past_midnight(self):
		windows = opening_windows(date(2026, 11, 6), self.HOURS)  # a Friday
		self.assertEqual(windows, [(datetime(2026, 11, 6, 18, 0), datetime(2026, 11, 7, 1, 0))])
		thursday = opening_windows(date(2026, 11, 5), self.HOURS)
		self.assertEqual(thursday[0][0].time(), time(12, 0))
		self.assertEqual(opening_windows(date(2026, 11, 7), self.HOURS), [])

	def test_smallest_free_table_wins(self):
		start, end = datetime(2026, 11, 6, 19), datetime(2026, 11, 6, 20, 30)
		self.assertEqual(pick_table(self.TABLES, 2, start, end, []), "T2")
		booked = [{"table": "T2", "start": datetime(2026, 11, 6, 18, 30), "end": datetime(2026, 11, 6, 20)}]
		self.assertEqual(pick_table(self.TABLES, 2, start, end, booked), "T4")
		self.assertIsNone(pick_table(self.TABLES, 8, start, end, []))
		self.assertEqual(pick_table(self.TABLES, 5, start, end, []), "T6")

	def test_buffer_between_bookings(self):
		a = (datetime(2026, 11, 6, 18), datetime(2026, 11, 6, 19, 30))
		self.assertFalse(overlaps(*a, datetime(2026, 11, 6, 19, 30), datetime(2026, 11, 6, 21)))
		self.assertTrue(
			overlaps(*a, datetime(2026, 11, 6, 19, 30), datetime(2026, 11, 6, 21), buffer_minutes=15)
		)

	def test_available_slots(self):
		windows = opening_windows(date(2026, 11, 6), self.HOURS)
		booked = [{"table": "T2", "start": datetime(2026, 11, 6, 19), "end": datetime(2026, 11, 6, 20, 30)}]
		slots = available_slots(
			windows,
			slot_minutes=30,
			duration_minutes=90,
			tables=self.TABLES[:1],
			bookings=booked,
			party_size=2,
			buffer_minutes=15,
			earliest=datetime(2026, 11, 6, 17),
		)
		labels = [s.strftime("%H:%M") for s in slots]
		self.assertNotIn("19:00", labels)
		self.assertNotIn("18:00", labels)  # ends 19:30, collides with the 19:00 booking
		self.assertIn("21:00", labels)
		self.assertEqual(labels[-1], "23:30")  # last start that ends by 01:00
		self.assertTrue(all(s >= datetime(2026, 11, 6, 17) for s in slots))

	def test_business_date(self):
		self.assertEqual(business_date(datetime(2026, 11, 7, 1, 30), time(4, 0)), date(2026, 11, 6))
		self.assertEqual(business_date(datetime(2026, 11, 7, 9, 0), time(4, 0)), date(2026, 11, 7))


class TestClosingAndMenu(UnitTestCase):
	def test_cash_drawer(self):
		counted = denomination_total(
			[
				{"denomination": 50, "count": 3},
				{"denomination": 0.25, "count": 6},
				{"denomination": 10, "count": 0},
			]
		)
		self.assertEqual(counted, 151.5)
		position = cash_position(100, 80.5, [20, 9])
		self.assertEqual(position["total_payouts"], 29)
		self.assertEqual(position["expected_cash"], 151.5)

	def test_menu_engineering(self):
		result = {
			r["name"]: r["classification"]
			for r in menu_engineering(
				[
					{"name": "Burger", "qty": 400, "contribution": 6},
					{"name": "Steak", "qty": 200, "contribution": 18},
					{"name": "Salad", "qty": 300, "contribution": 3},
					{"name": "Soup", "qty": 30, "contribution": 2},
				]
			)
		}
		self.assertEqual(
			result, {"Burger": "Plowhorse", "Steak": "Star", "Salad": "Plowhorse", "Soup": "Dog"}
		)
		self.assertEqual(menu_engineering([]), [])


class TestLinesAndUnits(UnitTestCase):
	def test_line_amount_includes_modifiers(self):
		self.assertEqual(line_amount(2, 10, 1.5), 23)
		self.assertEqual(line_amount(None, 10), 0)

	def test_net_price(self):
		self.assertAlmostEqual(net_price(118, 18), 100)
		self.assertEqual(net_price(118, 18, prices_include_tax=False), 118)
		self.assertEqual(net_price(50, 0), 50)

	def test_stock_units(self):
		self.assertEqual(to_stock_units(500, 1000), 0.5)
		self.assertEqual(to_stock_units(3, 0), 3)

	def test_minutes_between(self):
		self.assertEqual(minutes_between(datetime(2026, 5, 1, 19, 0), datetime(2026, 5, 1, 19, 1, 30)), 1.5)
		self.assertEqual(minutes_between(None, datetime(2026, 5, 1, 19, 0)), 0)
