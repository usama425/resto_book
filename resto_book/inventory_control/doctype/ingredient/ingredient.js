// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Ingredient", {
	refresh(frm) {
		if (frm.is_new()) return;
		frm.add_custom_button(__("Stock Movements"), () => frappe.set_route("List", "Ingredient Ledger Entry", { ingredient: frm.doc.name }), __("View"));
		frm.add_custom_button(__("Purchase"), () => frappe.new_doc("Ingredient Purchase"), __("Create"));
		frm.add_custom_button(__("Wastage"), () => frappe.new_doc("Wastage Entry"), __("Create"));
		frm.call("get_stock_by_outlet").then((r) => {
			const rows = r.message || [];
			const e = resto.escape;
			frm.get_field("stock_by_outlet").$wrapper.html(
				rows.length
					? `<table class="table table-sm"><thead><tr><th>${__("Outlet")}</th><th class="text-right">${__("In Stock")}</th><th>${__("Last Movement")}</th></tr></thead>
					<tbody>${rows
						.map(
							(s) => `<tr><td>${e(s.outlet)}</td><td class="text-right">${format_number(s.actual_qty, null, 3)} ${e(frm.doc.stock_unit)}</td>
							<td>${s.last_updated ? frappe.datetime.str_to_user(s.last_updated) : ""}</td></tr>`
						)
						.join("")}</tbody></table>`
					: `<div class="text-muted small">${__("No stock movements yet. Receive it with an Ingredient Purchase.")}</div>`
			);
		});
		if (frm.doc.stock_status !== "OK") {
			frm.dashboard.set_headline_alert(
				frm.doc.stock_status === "Out" ? __("Out of stock") : __("Below the reorder level"),
				frm.doc.stock_status === "Out" ? "red" : "orange"
			);
		}
	},
});
