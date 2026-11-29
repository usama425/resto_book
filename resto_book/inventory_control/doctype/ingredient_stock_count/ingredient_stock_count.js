// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Ingredient Stock Count", {
	refresh(frm) {
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Get Items"), () =>
				frm.call("get_items").then(() => {
					frm.dirty();
					frm.refresh_field("items");
				})
			).addClass("btn-primary");
		}
	},
});

frappe.ui.form.on("Ingredient Stock Count Item", {
	counted_qty(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, "difference", flt(row.counted_qty) - flt(row.system_qty));
		frappe.model.set_value(cdt, cdn, "difference_value", (flt(row.counted_qty) - flt(row.system_qty)) * flt(row.valuation_rate));
	},
});
