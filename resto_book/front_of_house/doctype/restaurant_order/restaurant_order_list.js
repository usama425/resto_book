frappe.listview_settings["Restaurant Order"] = {
	add_fields: ["status", "docstatus", "kitchen_status"],
	get_indicator(doc) {
		if (doc.docstatus === 1) return [__("Paid"), "green", "docstatus,=,1"];
		if (doc.docstatus === 2) return [__("Refunded"), "red", "docstatus,=,2"];
		return resto.indicator(doc.status);
	},
};
