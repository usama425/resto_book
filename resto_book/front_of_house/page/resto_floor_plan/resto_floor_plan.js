// Floor Plan: every table with its live status, open bill, time seated and kitchen progress, plus the
// next bookings. Tap a table to start or open its order, seat a booking or mark the table clean.
frappe.pages["resto-floor-plan"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Floor Plan"), single_column: true });
	wrapper.floor = new resto.FloorPlan(page);
};

frappe.pages["resto-floor-plan"].on_page_show = function (wrapper) {
	wrapper.floor && wrapper.floor.show();
};

frappe.pages["resto-floor-plan"].on_page_hide = function (wrapper) {
	wrapper.floor && wrapper.floor.hide();
};

frappe.provide("resto");

resto.FloorPlan = class FloorPlan {
	constructor(page) {
		this.page = page;
		this.data = { tables: [], reservations: [], takeaway: [] };
		this.outlet = page.add_field({
			fieldname: "outlet",
			label: __("Outlet"),
			fieldtype: "Link",
			options: "Restaurant Outlet",
			change: () => this.refresh(),
		});
		page.set_primary_action(__("New Order"), () => frappe.set_route("resto-pos"), "add");
		page.add_inner_button(__("Kitchen Display"), () => frappe.set_route("resto-kitchen-display"));
		page.add_inner_button(__("Reservations"), () => frappe.set_route("List", "Table Reservation", "Calendar"));
		this.$body = $(`<div class="rb-floor">
			<div class="rb-floor__main">
				<div class="rb-floor__legend"></div>
				<div class="rb-floor__areas"></div>
			</div>
			<div class="rb-floor__side">
				<div class="rb-panel"><div class="rb-panel__head">${__("Coming Up")}</div><div class="rb-floor__bookings"></div></div>
				<div class="rb-panel"><div class="rb-panel__head">${__("Takeaway and Delivery")}</div><div class="rb-floor__takeaway"></div></div>
			</div>
		</div>`).appendTo(page.main);
		this.$body.on("click", ".rb-table", (e) => this.table_actions($(e.currentTarget).data("name")));
		this.$body.on("click", "[data-seat]", (e) => this.seat($(e.currentTarget).data("seat")));
		this.$body.on("click", "[data-order]", (e) => frappe.set_route("resto-pos", { order: $(e.currentTarget).data("order") }));
		this._on_update = () => {
			clearTimeout(this._debounce);
			this._debounce = setTimeout(() => this.refresh(), 400);
		};
	}

	show() {
		["resto_table_update", "resto_order_update", "resto_reservation_update", "resto_kitchen_update"].forEach((ev) =>
			frappe.realtime.on(ev, this._on_update)
		);
		this.refresh();
		this.ticker = setInterval(() => this.render(), 60 * 1000);
	}

	hide() {
		["resto_table_update", "resto_order_update", "resto_reservation_update", "resto_kitchen_update"].forEach((ev) =>
			frappe.realtime.off(ev, this._on_update)
		);
		clearInterval(this.ticker);
	}

	refresh() {
		return frappe.xcall("resto_book.api.get_floor", { outlet: this.outlet.get_value() || null }).then((data) => {
			this.data = data;
			this.offset = resto.clock_offset(data.now);
			this.render();
			if (!this.outlet.get_value() && data.outlet) this.outlet.set_value(data.outlet);
		});
	}

	render() {
		const e = resto.escape;
		const tables = this.data.tables || [];
		const counts = {};
		tables.forEach((t) => (counts[t.status] = (counts[t.status] || 0) + 1));
		this.$body.find(".rb-floor__legend").html(
			["Available", "Occupied", "Reserved", "Needs Cleaning", "Out of Service"]
				.map((s) => `<span class="rb-legend rb-legend--${frappe.scrub(s)}">${__(s)} <b>${counts[s] || 0}</b></span>`)
				.join("")
		);
		const areas = {};
		tables.forEach((t) => (areas[t.area || __("Floor")] = areas[t.area || __("Floor")] || []).push(t));
		this.$body.find(".rb-floor__areas").html(
			Object.entries(areas)
				.map(
					([area, list]) => `<div class="rb-area"><div class="rb-area__name">${e(area)}</div>
					<div class="rb-area__tables">${list.map((t) => this.table_html(t)).join("")}</div></div>`
				)
				.join("") || `<div class="text-muted">${__("No tables yet. Add Dining Tables (or load the sample data in RestoBook Settings).")}</div>`
		);
		const bookings = this.data.reservations || [];
		this.$body.find(".rb-floor__bookings").html(
			bookings.length
				? bookings
						.map(
							(r) => `<div class="rb-booking">
							<div><b>${moment(r.start_datetime).format("HH:mm")}</b> ${e(r.guest_name)} · ${r.party_size}p
								${r.table ? `· ${e((tables.find((t) => t.name === r.table) || {}).table_number || "")}` : ""}
								${r.status === "Requested" ? resto.pill("Requested") : ""}</div>
							${r.special_requests ? `<div class="text-muted small">${e(r.special_requests)}</div>` : ""}
							${r.status === "Confirmed" ? `<button class="btn btn-xs btn-default" data-seat="${e(r.name)}">${__("Seat")}</button>` : ""}
						</div>`
						)
						.join("")
				: `<div class="text-muted small">${__("No bookings in the next few hours.")}</div>`
		);
		const takeaway = this.data.takeaway || [];
		this.$body.find(".rb-floor__takeaway").html(
			takeaway.length
				? takeaway
						.map(
							(o) => `<div class="rb-booking" data-order="${e(o.name)}" role="button">
							<b>#${o.order_no}</b> ${resto.pill(o.kitchen_status)} <span class="pull-right">${resto.money(o.grand_total)}</span></div>`
						)
						.join("")
				: `<div class="text-muted small">${__("No open takeaway or delivery orders.")}</div>`
		);
	}

	table_html(t) {
		const e = resto.escape;
		const o = t.order;
		const minutes = t.occupied_since ? resto.minutes_since(t.occupied_since, this.offset) : null;
		const booking = t.next_booking;
		return `<div class="rb-table rb-table--${frappe.scrub(t.status)} rb-table--${frappe.scrub(t.shape || "Square")}" data-name="${e(t.name)}">
			<div class="rb-table__number">${e(t.table_number)}</div>
			<div class="rb-table__seats">${__("{0} seats", [t.seats])}</div>
			${
				o
					? `<div class="rb-table__order">#${o.order_no} · ${o.covers || "-"}p · ${resto.duration(minutes)}</div>
					   <div class="rb-table__total">${resto.money(o.grand_total)}</div>
					   <div class="rb-table__kitchen">${resto.pill(o.kitchen_status)}</div>`
					: `<div class="rb-table__status">${__(t.status)}</div>`
			}
			${booking ? `<div class="rb-table__booking">${moment(booking.start_datetime).format("HH:mm")} · ${e(booking.guest_name)}</div>` : ""}
		</div>`;
	}

	table_actions(name) {
		const t = (this.data.tables || []).find((x) => x.name === name);
		if (!t) return;
		if (t.order) {
			frappe.set_route("resto-pos", { order: t.order.name });
			return;
		}
		const actions = [];
		if (["Available", "Reserved"].includes(t.status)) {
			actions.push([__("Start an Order"), () => frappe.set_route("resto-pos", { table: t.name })]);
			if (t.next_booking && t.next_booking.status === "Confirmed")
				actions.push([__("Seat {0}", [t.next_booking.guest_name]), () => this.seat(t.next_booking.name)]);
			actions.push([__("Out of Service"), () => this.set_status(t, "Out of Service")]);
		} else if (t.status === "Needs Cleaning") {
			actions.push([__("Mark Clean"), () => this.set_status(t, "Available")]);
		} else if (t.status === "Out of Service") {
			actions.push([__("Back in Service"), () => this.set_status(t, "Available")]);
		} else if (t.status === "Occupied") {
			actions.push([__("Mark Clean"), () => this.set_status(t, "Available")]);
		}
		const d = new frappe.ui.Dialog({ title: __("Table {0}", [t.table_number]), fields: [{ fieldtype: "HTML", fieldname: "buttons" }] });
		const $buttons = d.fields_dict.buttons.$wrapper.addClass("rb-actions");
		actions.forEach(([label, fn]) =>
			$(`<button class="btn btn-default btn-block">${resto.escape(label)}</button>`)
				.appendTo($buttons)
				.on("click", () => {
					d.hide();
					fn();
				})
		);
		d.show();
	}

	set_status(t, status) {
		frappe
			.call("run_doc_method", { dt: "Dining Table", dn: t.name, method: "set_floor_status", args: JSON.stringify({ status }) })
			.then(() => this.refresh());
	}

	seat(reservation) {
		frappe
			.call("run_doc_method", { dt: "Table Reservation", dn: reservation, method: "seat" })
			.then((r) => r.message && frappe.set_route("resto-pos", { order: r.message }));
	}
};
