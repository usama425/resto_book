# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

"""End-of-day: sales and payments of the business day, the cash count and the lock on the day."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate

from resto_book.utils import calculations as calc
from resto_book.utils.orders import OPEN_STATUSES, business_date_for
from resto_book.utils.settings import get_settings, require_outlet


class DayClosing(Document):
	def validate(self):
		require_outlet(self)
		if getdate(self.business_date) > business_date_for(self.outlet):
			frappe.throw(_("You cannot close a business day that has not started yet."))
		other = frappe.db.get_value(
			"Day Closing",
			{
				"outlet": self.outlet,
				"business_date": self.business_date,
				"docstatus": ("<", 2),
				"name": ("!=", self.name),
			},
			"name",
		)
		if other:
			frappe.throw(_("{0} already closes this day.").format(other))
		if flt(self.opening_float) < 0:
			frappe.throw(_("The opening float cannot be negative."))
		for row in self.payouts:
			if flt(row.amount) <= 0:
				frappe.throw(_("Payout row {0}: enter an amount above zero.").format(row.idx))
		self.summarize()
		self.fill_denominations()
		self.fill_payments()
		self.count_cash()

	def day_filters(self, **extra) -> dict:
		return {"outlet": self.outlet, "business_date": self.business_date, **extra}

	def summarize(self):
		orders = frappe.get_all(
			"Restaurant Order",
			filters=self.day_filters(docstatus=1),
			fields=[
				"covers",
				"items_total",
				"discount_amount",
				"service_charge",
				"tax_amount",
				"rounding_adjustment",
				"grand_total",
				"tip_amount",
			],
		)
		total = lambda field: calc.money(sum(flt(o.get(field)) for o in orders))  # noqa: E731
		self.orders_count = len(orders)
		self.covers = sum(cint(o.covers) for o in orders)
		self.gross_sales = total("items_total")
		self.discounts = total("discount_amount")
		self.service_charge = total("service_charge")
		self.tax = total("tax_amount")
		self.total_billed = total("grand_total")
		self.tips = total("tip_amount")
		self.net_sales = calc.money(self.total_billed - self.tax - total("rounding_adjustment"))
		self.average_check = calc.money(self.total_billed / self.orders_count) if self.orders_count else 0
		refunded = frappe.get_all(
			"Restaurant Order", filters=self.day_filters(docstatus=2), fields=["grand_total"]
		)
		voided = frappe.db.count("Restaurant Order", self.day_filters(docstatus=0, status="Cancelled"))
		self.cancelled_orders = len(refunded) + voided
		self.cancelled_value = calc.money(sum(flt(o.grand_total) for o in refunded))
		self.open_orders = frappe.db.count(
			"Restaurant Order", self.day_filters(docstatus=0, status=("in", OPEN_STATUSES))
		)

	def fill_denominations(self):
		if self.denominations:
			for row in self.denominations:
				row.amount = calc.money(flt(row.denomination) * cint(row.count))
			return
		for value in (get_settings().denominations or "").splitlines():
			if flt(value) > 0:
				self.append("denominations", {"denomination": flt(value), "count": 0, "amount": 0})

	def fill_payments(self):
		"""Expected takings per payment method. A counted amount someone typed in is kept; untouched rows
		follow the expected amount as more bills are settled."""
		expected = {
			r.payment_method: r
			for r in frappe.db.sql(
				"""select p.payment_method, count(*) as transactions, sum(p.amount) as amount
				from `tabRestaurant Order Payment` p
				join `tabRestaurant Order` o on o.name = p.parent
				where o.docstatus = 1 and o.outlet = %s and o.business_date = %s and p.parenttype = 'Restaurant Order'
				group by p.payment_method""",
				(self.outlet, self.business_date),
				as_dict=True,
			)
		}
		previous = {r.payment_method: r for r in self.payments}
		self.set("payments", [])
		for method in sorted(set(expected) | set(previous)):
			row = expected.get(method) or frappe._dict(transactions=0, amount=0)
			old = previous.get(method)
			edited = old and abs(flt(old.counted_amount) - flt(old.expected_amount)) > 0.005
			counted = flt(old.counted_amount) if edited else flt(row.amount)
			if not flt(row.amount) and not counted:
				continue
			self.append(
				"payments",
				{
					"payment_method": method,
					"is_cash": cint(frappe.get_cached_value("Restaurant Payment Method", method, "is_cash")),
					"transactions": cint(row.transactions),
					"expected_amount": calc.money(row.amount),
					"counted_amount": calc.money(counted),
					"difference": calc.money(counted - flt(row.amount)),
				},
			)

	def count_cash(self):
		cash_rows = [r for r in self.payments if r.is_cash]
		self.cash_sales = calc.money(sum(flt(r.expected_amount) for r in cash_rows))
		position = calc.cash_position(self.opening_float, self.cash_sales, [r.amount for r in self.payouts])
		self.total_payouts = position["total_payouts"]
		self.expected_cash = position["expected_cash"]
		self.counted_cash = calc.denomination_total([r.as_dict() for r in self.denominations])
		counted_any = any(cint(r.count) for r in self.denominations)
		self.over_short = calc.money(self.counted_cash - self.expected_cash) if counted_any else 0
		if counted_any and len(cash_rows) == 1:
			# one cash method: the drawer count is its settlement
			row = cash_rows[0]
			row.counted_amount = calc.money(flt(row.expected_amount) + self.over_short)
			row.difference = self.over_short

	def before_submit(self):
		if cint(self.open_orders):
			orders = frappe.get_all(
				"Restaurant Order",
				filters=self.day_filters(docstatus=0, status=("in", OPEN_STATUSES)),
				pluck="title",
				limit=10,
			)
			frappe.throw(
				_("Settle or void the open orders first: {0}").format(", ".join(orders)),
				title=_("Open Orders"),
			)
		if not any(cint(r.count) for r in self.denominations) and flt(self.cash_sales) > 0:
			frappe.throw(_("Count the cash in the drawer before closing the day."))

	def before_cancel(self):
		je = self.get("journal_entry")
		if je and frappe.db.get_value("Journal Entry", je, "docstatus") == 1:
			frappe.throw(_("Cancel Journal Entry {0} first.").format(je))

	@frappe.whitelist()
	def make_journal_entry(self):
		self.check_permission("write")
		if self.docstatus != 1:
			frappe.throw(_("Submit the day closing first."))
		from resto_book.utils.accounting import make_closing_journal_entry

		return make_closing_journal_entry(self)
