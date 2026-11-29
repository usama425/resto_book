frappe.listview_settings["Ingredient Ledger Entry"] = {
	add_fields: ["qty_change", "is_cancelled"],
	get_indicator(doc) {
		if (doc.is_cancelled) return [__("Cancelled"), "gray", "is_cancelled,=,1"];
		return flt(doc.qty_change) >= 0 ? [__("In"), "green", "qty_change,>=,0"] : [__("Out"), "orange", "qty_change,<,0"];
	},
};
