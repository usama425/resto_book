// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Kitchen Order", {
	refresh(frm) {
		if (frm.is_new()) return;
		const move = (label, status, group) =>
			frm.add_custom_button(__(label), () =>
				frappe.xcall("resto_book.api.update_ticket", { name: frm.doc.name, status }).then(() => frm.reload_doc()), group
			);
		if (frm.doc.status === "Queued") move("Start", "In Progress");
		if (["Queued", "In Progress"].includes(frm.doc.status)) move("Ready", "Ready");
		if (frm.doc.status === "Ready") {
			move("Served", "Served");
			move("Recall", "In Progress", __("Status"));
		}
		frm.add_custom_button(__("Kitchen Display"), () => frappe.set_route("resto-kitchen-display"), __("View"));
		if (frm.doc.restaurant_order) {
			frm.add_custom_button(__("Order"), () => frappe.set_route("Form", "Restaurant Order", frm.doc.restaurant_order), __("View"));
		}
		if (frm.doc.kot_type === "Void") frm.set_intro(__("VOID ticket: stop preparing these dishes."), "red");
	},
});
