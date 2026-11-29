// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Restaurant Order", {
	setup(frm) {
		frm.set_query("table", () => ({ filters: { outlet: frm.doc.outlet, is_active: 1 } }));
		frm.set_query("order_channel", () => ({ filters: { order_type: frm.doc.order_type, is_active: 1 } }));
		frm.set_query("menu_item", "items", () => ({ filters: { is_active: 1, available: 1 } }));
		frm.set_query("payment_method", "payments", () => ({ filters: { is_active: 1 } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		const open = frm.doc.docstatus === 0 && ["Open", "In Kitchen", "Ready", "Served"].includes(frm.doc.status);
		if (open) {
			frm.add_custom_button(__("Open in POS"), () => frappe.set_route("resto-pos", { order: frm.doc.name })).addClass("btn-primary");
			frm.add_custom_button(__("Send to Kitchen"), () =>
				frm.save().then(() =>
					frm.call("send_to_kitchen").then((r) => {
						frappe.show_alert({ message: __("{0} ticket(s) sent", [(r.message || []).length]), indicator: "green" });
						frm.reload_doc();
					})
				), __("Kitchen")
			);
			frm.add_custom_button(__("Mark Served"), () => frm.call("mark_served").then(() => frm.reload_doc()), __("Kitchen"));
			if (frm.doc.order_type === "Dine-in") {
				frm.add_custom_button(__("Move Table"), () =>
					frappe.prompt(
						[{ fieldname: "table", fieldtype: "Link", options: "Dining Table", label: __("New table"), reqd: 1,
							get_query: () => ({ filters: { outlet: frm.doc.outlet, is_active: 1, status: ["in", ["Available", "Reserved"]] } }) }],
						(v) => frm.call("move_table", { table: v.table }).then(() => frm.reload_doc()),
						__("Move Table"),
						__("Move")
					), __("Actions")
				);
			}
			frm.add_custom_button(__("Void Order"), () =>
				frappe.prompt(
					[{ fieldname: "reason", fieldtype: "Data", label: __("Reason"), reqd: 1 }],
					(v) => frm.call("void_order", { reason: v.reason }).then(() => frm.reload_doc()),
					__("Void this order?"),
					__("Void")
				), __("Actions")
			);
		}
		if (frm.doc.docstatus === 1) {
			frm.add_custom_button(__("Print Bill"), () => frappe.utils.print(frm.doctype, frm.doc.name, "RestoBook Guest Bill"));
			if (frappe.user.has_role("Restaurant Manager") || frappe.user.has_role("System Manager")) {
				frm.add_custom_button(__("Refund"), () =>
					frappe.prompt(
						[{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 }],
						(v) => frm.call("refund", { reason: v.reason }).then(() => frm.reload_doc()),
						__("Refund this bill?"),
						__("Refund")
					), __("Actions")
				);
			}
		}
		if (frm.doc.status === "Cancelled" && frm.doc.docstatus === 0) {
			frm.set_intro(__("This order was voided: {0}", [frm.doc.cancellation_reason || ""]), "red");
		}
	},
});

frappe.ui.form.on("Restaurant Order Item", {
	qty(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		frappe.model.set_value(cdt, cdn, "amount", flt(row.qty) * (flt(row.rate) + flt(row.modifier_amount)));
	},
});
