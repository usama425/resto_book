frappe.listview_settings["Ingredient"] = {
	add_fields: ["stock_status", "is_active"],
	get_indicator(doc) {
		if (!doc.is_active) return [__("Inactive"), "gray", "is_active,=,0"];
		return resto.indicator(doc.stock_status, "stock_status");
	},
};
