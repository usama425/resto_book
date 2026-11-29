// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.query_reports["Ingredient Stock Balance"] = {
	filters: [
		{ fieldname: "outlet", label: __("Outlet"), fieldtype: "Link", options: "Restaurant Outlet" },
		{
			fieldname: "ingredient_group",
			label: __("Group"),
			fieldtype: "Select",
			options: ["", "Meat", "Poultry", "Seafood", "Dairy", "Produce", "Bakery", "Dry Goods", "Spices", "Oils and Sauces", "Beverages", "Alcohol", "Frozen", "Packaging", "Cleaning", "Other"],
		},
		{ fieldname: "only_low", label: __("Only Low or Out"), fieldtype: "Check" },
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (data && column.fieldname === "status") {
			value = resto.pill(data.status);
		}
		return value;
	},
};
