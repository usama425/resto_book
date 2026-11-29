// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Recipe", {
	setup(frm) {
		frm.set_query("sub_recipe", "ingredients", () => ({ filters: { recipe_type: "Prep", name: ["!=", frm.doc.name || ""] } }));
		frm.set_query("ingredient", "ingredients", () => ({ filters: { is_active: 1 } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.perm[1] && frm.perm[1].read) {
			frm.add_custom_button(__("Refresh Costs"), () => frm.call("refresh_costs").then(() => frm.reload_doc()));
		}
		if (frm.doc.menu_item) {
			frm.add_custom_button(__("Dish"), () => frappe.set_route("Form", "Menu Item", frm.doc.menu_item), __("View"));
		}
	},
});

frappe.ui.form.on("Recipe Ingredient", {
	ingredient(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.ingredient) {
			frappe.model.set_value(cdt, cdn, "sub_recipe", null);
			frappe.db.get_value("Ingredient", row.ingredient, "recipe_unit").then((r) => frappe.model.set_value(cdt, cdn, "unit", r.message.recipe_unit));
		}
	},
	sub_recipe(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.sub_recipe) {
			frappe.model.set_value(cdt, cdn, "ingredient", null);
			frappe.db.get_value("Recipe", row.sub_recipe, "yield_unit").then((r) => frappe.model.set_value(cdt, cdn, "unit", r.message.yield_unit));
		}
	},
	qty: gross,
	waste_percent: gross,
});

function gross(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const waste = Math.min(Math.max(flt(row.waste_percent), 0), 95);
	frappe.model.set_value(cdt, cdn, "gross_qty", flt(row.qty) / (1 - waste / 100));
}
