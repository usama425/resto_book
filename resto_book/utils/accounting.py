"""Optional ERPNext accounting.

With ERPNext installed, a submitted Day Closing can be booked as one draft Journal Entry for an accountant to
review: each payment method's takings are debited to its account; sales, service charge, tax and tips are
credited; and the cash over / short goes to its own account. Nothing here runs without ERPNext: the custom
accounting fields do not exist, the button is hidden and the Journal Entry hooks never fire.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from resto_book.utils import calculations as calc
from resto_book.utils.settings import erpnext_installed, get_settings, settings_link


def _require(value, label):
	if not value:
		frappe.throw(
			_("Set {0} in {1} (Accounting tab).").format(frappe.bold(_(label)), settings_link()),
			title=_("Setup Required"),
		)
	return value


def make_closing_journal_entry(closing) -> str:
	if not erpnext_installed():
		frappe.throw(_("Install ERPNext to book day closings in accounts."))
	if not closing.meta.has_field("journal_entry"):
		frappe.throw(_("Run bench migrate to add the accounting fields."))
	if closing.get("journal_entry") and frappe.db.get_value(
		"Journal Entry", closing.journal_entry, "docstatus"
	) in (0, 1):
		frappe.throw(_("Journal Entry {0} already exists for this day.").format(closing.journal_entry))
	settings = get_settings()
	company = _require(settings.get("company"), "Company")
	cost_center = settings.get("cost_center") or frappe.get_cached_value("Company", company, "cost_center")
	sales_account = _require(settings.get("sales_account"), "Sales Account")
	tax_rate = flt(settings.tax_rate)

	rows = []

	def add(account, debit=0.0, credit=0.0):
		debit, credit = calc.money(debit), calc.money(credit)
		if debit or credit:
			rows.append(
				{
					"account": account,
					"debit_in_account_currency": debit,
					"credit_in_account_currency": credit,
					"cost_center": cost_center,
				}
			)

	for payment in closing.payments:
		if not flt(payment.expected_amount):
			continue
		account = frappe.db.get_value("Restaurant Payment Method", payment.payment_method, "account")
		if not account:
			frappe.throw(
				_("Set the account of payment method {0}.").format(frappe.bold(payment.payment_method)),
				title=_("Setup Required"),
			)
		add(account, debit=payment.expected_amount)

	service_ex_tax = flt(closing.service_charge)
	if cint(settings.prices_include_tax) and tax_rate:
		service_ex_tax = flt(closing.service_charge) * 100 / (100 + tax_rate)
	service_account = settings.get("service_charge_account")
	sales_credit = flt(closing.total_billed) - flt(closing.tax) - (service_ex_tax if service_account else 0)
	add(sales_account, credit=sales_credit)
	if service_account:
		add(service_account, credit=service_ex_tax)
	if flt(closing.tax):
		add(_require(settings.get("tax_account"), "Tax Account"), credit=closing.tax)
	if flt(closing.tips):
		add(_require(settings.get("tips_account"), "Tips Payable Account"), credit=closing.tips)

	if flt(closing.over_short):
		cash_method = next((p.payment_method for p in closing.payments if p.is_cash), None)
		cash_account = (
			frappe.db.get_value("Restaurant Payment Method", cash_method, "account") if cash_method else None
		)
		over_short_account = _require(settings.get("cash_over_short_account"), "Cash Over / Short Account")
		if cash_account:
			if flt(closing.over_short) > 0:
				add(cash_account, debit=closing.over_short)
				add(over_short_account, credit=closing.over_short)
			else:
				add(over_short_account, debit=-flt(closing.over_short))
				add(cash_account, credit=-flt(closing.over_short))

	debits = calc.money(sum(r["debit_in_account_currency"] for r in rows))
	credits = calc.money(sum(r["credit_in_account_currency"] for r in rows))
	if abs(debits - credits) > 0.01:
		# rounding of the inclusive-tax split: absorb in sales
		difference = calc.money(debits - credits)
		for row in rows:
			if row["account"] == sales_account and row["credit_in_account_currency"]:
				row["credit_in_account_currency"] = calc.money(row["credit_in_account_currency"] + difference)
				break
	je = frappe.new_doc("Journal Entry")
	je.update(
		{
			"voucher_type": "Journal Entry",
			"company": company,
			"posting_date": closing.business_date,
			"user_remark": _("Day closing {0}: {1}, {2}").format(
				closing.name, closing.outlet, frappe.format(closing.business_date, "Date")
			),
		}
	)
	for row in rows:
		je.append("accounts", row)
	je.flags.ignore_permissions = True
	je.insert()
	closing.db_set("journal_entry", je.name)
	return je.name


def on_journal_entry_cancel(doc, method=None):
	"""Free the Day Closing so the day can be booked again (and let the cancel through)."""
	doc.ignore_linked_doctypes = (*tuple(doc.get("ignore_linked_doctypes") or ()), "Day Closing")
	_unlink(doc)


def on_journal_entry_trash(doc, method=None):
	_unlink(doc)


def _unlink(doc):
	if frappe.db.has_column("Day Closing", "journal_entry"):
		frappe.db.sql("update `tabDay Closing` set journal_entry = null where journal_entry = %s", doc.name)
