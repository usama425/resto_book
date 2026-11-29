// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Dining Table", {
	refresh(frm) {
		if (frm.is_new()) return;
		if (frm.doc.current_order) {
			frm.add_custom_button(__("Open Order"), () => frappe.set_route("resto-pos", { order: frm.doc.current_order }));
			return;
		}
		const set = (status) => frm.call("set_floor_status", { status }).then(() => frm.reload_doc());
		if (frm.doc.status !== "Available") frm.add_custom_button(__("Mark Available"), () => set("Available"));
		if (frm.doc.status !== "Out of Service") frm.add_custom_button(__("Out of Service"), () => set("Out of Service"), __("Status"));
		frm.add_custom_button(__("Start Order"), () => frappe.set_route("resto-pos", { table: frm.doc.name }));
	},
});
