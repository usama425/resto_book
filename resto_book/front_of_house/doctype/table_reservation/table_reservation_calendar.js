frappe.views.calendar["Table Reservation"] = {
	field_map: {
		start: "start_datetime",
		end: "end_datetime",
		id: "name",
		title: "guest_name",
	},
	filters: [
		{ fieldtype: "Link", fieldname: "outlet", options: "Restaurant Outlet", label: __("Outlet") },
		{ fieldtype: "Select", fieldname: "status", options: "\nRequested\nConfirmed\nSeated\nCompleted\nCancelled\nNo Show", label: __("Status") },
	],
	get_events_method: "frappe.desk.calendar.get_events",
};
