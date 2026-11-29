// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Day Closing", {
	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Refresh Figures"), () => frm.save());
			if (cint(frm.doc.open_orders)) {
				frm.set_intro(__("{0} order(s) are still open for this day. Settle or void them before closing.", [frm.doc.open_orders]), "orange");
			} else if (!frm.is_new()) {
				frm.set_intro(__("Count the drawer below, enter what card terminals and apps settled, then submit to close the day."), "blue");
			}
		}
		if (frm.doc.docstatus === 1 && frm.fields_dict.journal_entry) {
			if (frm.doc.journal_entry) {
				frm.add_custom_button(__("Journal Entry"), () => frappe.set_route("Form", "Journal Entry", frm.doc.journal_entry), __("View"));
			} else {
				frm.add_custom_button(__("Book in Accounts"), () =>
					frm.call("make_journal_entry").then((r) => r.message && frappe.set_route("Form", "Journal Entry", r.message))
				);
			}
		}
		frm.add_custom_button(__("Sales Summary"), () =>
			frappe.set_route("query-report", "Restaurant Sales Summary", {
				outlet: frm.doc.outlet,
				from_date: frm.doc.business_date,
				to_date: frm.doc.business_date,
				group_by: "Payment Method",
			}), __("View")
		);
	},
});

frappe.ui.form.on("Day Closing Denomination", {
	count(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, "amount", flt(row.denomination) * cint(row.count));
		const counted = (frm.doc.denominations || []).reduce((s, r) => s + flt(r.denomination) * cint(r.count), 0);
		frm.set_value("counted_cash", counted);
		frm.set_value("over_short", counted - flt(frm.doc.expected_cash));
	},
});
