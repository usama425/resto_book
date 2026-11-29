// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Table Reservation", {
	setup(frm) {
		frm.set_query("table", () => ({
			filters: { outlet: frm.doc.outlet, is_active: 1, seats: [">=", cint(frm.doc.party_size) || 1] },
		}));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		const act = (label, method, args, group) =>
			frm.add_custom_button(__(label), () => frm.call(method, args).then((r) => {
				if (method === "seat" && r.message) frappe.set_route("resto-pos", { order: r.message });
				else frm.reload_doc();
			}), group);
		if (frm.doc.status === "Requested") act("Confirm", "confirm", {});
		if (["Confirmed", "No Show"].includes(frm.doc.status)) act("Seat Guests", "seat", {});
		if (frm.doc.status === "Confirmed") act("No Show", "mark_no_show", {}, __("Status"));
		if (["Requested", "Confirmed"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Cancel Booking"), () =>
				frappe.prompt(
					[{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") }],
					(v) => frm.call("cancel_booking", { reason: v.reason }).then(() => frm.reload_doc()),
					__("Cancel Booking"),
					__("Cancel Booking")
				), __("Status")
			);
		}
		if (frm.doc.restaurant_order) {
			frm.add_custom_button(__("Order"), () => frappe.set_route("Form", "Restaurant Order", frm.doc.restaurant_order), __("View"));
		}
		if (frm.doc.special_requests) frm.set_intro(frm.doc.special_requests, "blue");
	},
});
