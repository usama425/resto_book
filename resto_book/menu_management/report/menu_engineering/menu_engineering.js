// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Menu Engineering"] = {
	filters: [
		{ fieldname: "outlet", label: __("Outlet"), fieldtype: "Link", options: "Restaurant Outlet" },
		{ fieldname: "from_date", label: __("From"), fieldtype: "Date", default: frappe.datetime.add_days(frappe.datetime.get_today(), -30), reqd: 1 },
		{ fieldname: "to_date", label: __("To"), fieldtype: "Date", default: frappe.datetime.get_today(), reqd: 1 },
		{ fieldname: "category", label: __("Category"), fieldtype: "Link", options: "Menu Category" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && column.fieldname === "classification") {
			const color = { Star: "green", Plowhorse: "blue", Puzzle: "orange", Dog: "red" }[data.classification] || "gray";
			value = `<span class="indicator-pill ${color}">${__(data.classification)}</span>`;
		}
		return value;
	},
};
