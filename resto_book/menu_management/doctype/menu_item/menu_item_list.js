frappe.listview_settings["Menu Item"] = {
	add_fields: ["available", "is_active"],
	get_indicator(doc) {
		if (!doc.is_active) return [__("Off Menu"), "gray", "is_active,=,0"];
		if (!doc.available) return [__("Sold Out"), "red", "available,=,0"];
		return [__("Available"), "green", "available,=,1"];
	},
};
