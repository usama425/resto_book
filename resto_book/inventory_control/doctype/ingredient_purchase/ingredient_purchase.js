// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Ingredient Purchase", {
	setup(frm) {
		frm.set_query("ingredient", "items", () => ({ filters: { is_active: 1 } }));
	},
	items_remove: total,
});

frappe.ui.form.on("Ingredient Purchase Item", {
	ingredient(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.ingredient) return;
		frappe.db.get_value("Ingredient", row.ingredient, ["purchase_unit", "stock_unit"]).then((r) => {
			frappe.model.set_value(cdt, cdn, { purchase_unit: r.message.purchase_unit, stock_unit: r.message.stock_unit });
		});
	},
	qty: line,
	rate: line,
});

function line(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	frappe.model.set_value(cdt, cdn, "amount", flt(row.qty) * flt(row.rate));
	total(frm);
}

function total(frm) {
	frm.set_value("total_amount", (frm.doc.items || []).reduce((s, r) => s + flt(r.qty) * flt(r.rate), 0));
}
