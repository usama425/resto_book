// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("RestoBook Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Load Sample Data"), () =>
			frappe.confirm(
				__("Create a sample menu (dishes, recipes, ingredients with opening stock) and ten tables? Existing records are kept."),
				() =>
					frm.call("load_sample_data").then((r) => {
						const created = r.message || [];
						frappe.msgprint({
							title: __("Sample Data"),
							message: created.length ? created.map((c) => resto.escape(c)).join("<br>") : __("Everything was already there."),
						});
					})
			)
		);
		frm.add_custom_button(__("POS"), () => frappe.set_route("resto-pos"), __("Open"));
		frm.add_custom_button(__("Kitchen Display"), () => frappe.set_route("resto-kitchen-display"), __("Open"));
		frm.add_custom_button(__("Floor Plan"), () => frappe.set_route("resto-floor-plan"), __("Open"));
		frm.add_custom_button(__("Booking Page"), () => window.open("/book-a-table"), __("Open"));
	},
});
