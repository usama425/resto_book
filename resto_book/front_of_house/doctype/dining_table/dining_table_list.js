frappe.listview_settings["Dining Table"] = {
	add_fields: ["status", "seats"],
	get_indicator(doc) {
		return resto.indicator(doc.status);
	},
};
