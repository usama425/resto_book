// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Modifier Group", {
	setup(frm) {
		frm.set_query("ingredient", "options", () => ({ filters: { is_active: 1 } }));
	},
});
