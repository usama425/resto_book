frappe.listview_settings["Table Reservation"] = {
	add_fields: ["status", "party_size"],
	get_indicator(doc) {
		return resto.indicator(doc.status);
	},
};
