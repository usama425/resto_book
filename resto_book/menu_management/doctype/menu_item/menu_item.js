// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Menu Item", {
	refresh(frm) {
		if (frm.is_new()) return;
		const toggle = (available) =>
			frappe.xcall("resto_book.utils.menu.set_availability", { menu_item: frm.doc.name, available }).then(() => frm.reload_doc());
		if (frm.doc.available) frm.add_custom_button(__("Mark Sold Out"), () => toggle(0));
		else frm.add_custom_button(__("Available Again"), () => toggle(1)).addClass("btn-primary");
		if (frm.doc.recipe) {
			frm.add_custom_button(__("Recipe"), () => frappe.set_route("Form", "Recipe", frm.doc.recipe), __("View"));
		} else {
			frm.add_custom_button(__("Recipe"), () =>
				frappe.new_doc("Recipe", { recipe_name: `${frm.doc.name} Recipe`, recipe_type: "Menu Item", menu_item: frm.doc.name }), __("Create")
			);
		}
		if (frm.perm[1] && frm.perm[1].read) {
			frm.add_custom_button(__("Refresh Costing"), () => frm.call("refresh_costing").then(() => frm.reload_doc()), __("View"));
			if (frm.doc.recipe && flt(frm.doc.food_cost_percent) > flt(frm.doc.target_food_cost_percent || 30) + 5) {
				frm.dashboard.set_headline_alert(
					__("Food cost is {0}% of the price. At the target, the price would be {1}.", [
						flt(frm.doc.food_cost_percent, 1),
						format_currency(frm.doc.suggested_price),
					]),
					"orange"
				);
			}
		}
		if (!frm.doc.available) frm.set_intro(__("Sold out: guests and staff cannot order this dish right now."), "red");
	},
});
