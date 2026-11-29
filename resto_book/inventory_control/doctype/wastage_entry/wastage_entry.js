// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Wastage Entry", {
	setup(frm) {
		frm.set_query("ingredient", "items", () => ({ filters: { is_active: 1 } }));
		frm.set_query("menu_item", "items", () => ({ filters: { is_active: 1 } }));
	},
});

frappe.ui.form.on("Wastage Entry Item", {
	item_type(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, row.item_type === "Ingredient" ? "menu_item" : "ingredient", null);
		frappe.model.set_value(cdt, cdn, "unit", row.item_type === "Dish" ? "Portion" : "");
	},
	ingredient(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.ingredient) {
			frappe.db.get_value("Ingredient", row.ingredient, "stock_unit").then((r) => frappe.model.set_value(cdt, cdn, "unit", r.message.stock_unit));
		}
	},
});
