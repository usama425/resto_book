frappe.listview_settings["Kitchen Order"] = {
	add_fields: ["status", "kot_type", "is_late"],
	get_indicator(doc) {
		if (doc.kot_type === "Void" && doc.status === "Queued") return [__("Void"), "red", "kot_type,=,Void"];
		return resto.indicator(doc.status);
	},
};
