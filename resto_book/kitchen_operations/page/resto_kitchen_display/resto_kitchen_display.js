// Kitchen Display: live tickets per station. Tap a dish to tick it ready; the last tick bumps the ticket.
// Tickets turn amber and red as they age, new tickets chime, and every change arrives in real time.
frappe.pages["resto-kitchen-display"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Kitchen Display"), single_column: true });
	wrapper.kds = new resto.KitchenDisplay(page);
};

frappe.pages["resto-kitchen-display"].on_page_show = function (wrapper) {
	wrapper.kds && wrapper.kds.show();
};

frappe.pages["resto-kitchen-display"].on_page_hide = function (wrapper) {
	wrapper.kds && wrapper.kds.hide();
};

frappe.provide("resto");

resto.KitchenDisplay = class KitchenDisplay {
	constructor(page) {
		this.page = page;
		this.offset = 0;
		this.data = { tickets: [], stations: [] };
		this.sound = localStorage.getItem("resto_kds_sound") !== "0";
		this.outlet = page.add_field({
			fieldname: "outlet",
			label: __("Outlet"),
			fieldtype: "Link",
			options: "Restaurant Outlet",
			change: () => this.refresh(),
		});
		this.station = page.add_field({
			fieldname: "station",
			label: __("Station"),
			fieldtype: "Link",
			options: "Kitchen Station",
			default: localStorage.getItem("resto_kds_station") || "",
			change: () => {
				localStorage.setItem("resto_kds_station", this.station.get_value() || "");
				this.refresh();
			},
		});
		page.set_primary_action(__("Full Screen"), () => this.full_screen(), "expand");
		page.add_inner_button(__("Toggle Sound"), () => {
			this.sound = !this.sound;
			localStorage.setItem("resto_kds_sound", this.sound ? "1" : "0");
			frappe.show_alert(this.sound ? __("Sound on") : __("Sound off"));
		});
		this.$body = $(`<div class="rb-kds">
			<div class="rb-kds__summary"></div>
			<div class="rb-kds__board"></div>
			<div class="rb-kds__ready-head">${__("Recently ready")}</div>
			<div class="rb-kds__ready"></div>
		</div>`).appendTo(page.main);
		this.$body.on("click", ".rb-ticket__item", (e) => this.toggle_item($(e.currentTarget)));
		this.$body.on("click", "[data-action]", (e) => {
			e.stopPropagation();
			const $btn = $(e.currentTarget);
			this.update($btn.closest(".rb-ticket").data("name"), $btn.data("action"));
		});
		this._on_update = (data) => this.on_realtime(data);
	}

	show() {
		frappe.realtime.on("resto_kitchen_update", this._on_update);
		this.refresh();
		this.ticker = setInterval(() => this.render(), 30 * 1000);
		this.poll = setInterval(() => this.refresh(), 2 * 60 * 1000); // safety net if a socket event is missed
	}

	hide() {
		frappe.realtime.off("resto_kitchen_update", this._on_update);
		clearInterval(this.ticker);
		clearInterval(this.poll);
	}

	on_realtime(data) {
		if (!data) return;
		const outlet = this.outlet.get_value();
		if (outlet && data.outlet && data.outlet !== outlet) return;
		const station = this.station.get_value();
		const mine = !station || !data.station || data.station === station;
		if (data.event === "new" && mine && this.sound) resto.chime();
		clearTimeout(this._debounce);
		this._debounce = setTimeout(() => this.refresh(), 300);
	}

	refresh() {
		return frappe
			.xcall("resto_book.api.get_kitchen_tickets", {
				outlet: this.outlet.get_value() || null,
				station: this.station.get_value() || null,
			})
			.then((data) => {
				this.data = data;
				this.offset = resto.clock_offset(data.now);
				this.render();
				if (!this.outlet.get_value() && data.outlet) this.outlet.set_value(data.outlet);
			});
	}

	ticket_html(t) {
		const e = resto.escape;
		const minutes = resto.minutes_since(t.fired_on, this.offset);
		const state = t.status === "Ready" ? "ready" : minutes >= this.data.late ? "late" : minutes >= this.data.warn ? "warn" : "ok";
		const station = this.data.stations.find((s) => s.name === t.kitchen_station);
		const where = t.table_label ? __("Table {0}", [e(t.table_label)]) : __(t.order_type || "");
		const items = t.items
			.map(
				(i) => `<div class="rb-ticket__item ${i.status === "Ready" ? "is-ready" : ""}" data-row="${e(i.name)}">
					<span class="rb-ticket__qty">${flt(i.qty)}×</span>
					<span class="rb-ticket__dish">${e(i.item_name)}
						${i.modifiers ? `<small>${e(i.modifiers)}</small>` : ""}
						${i.notes ? `<em>${e(i.notes)}</em>` : ""}</span>
				</div>`
			)
			.join("");
		const actions =
			t.status === "Ready"
				? `<button class="btn btn-xs btn-default" data-action="In Progress">${__("Recall")}</button>
				   <button class="btn btn-xs btn-default" data-action="Served">${__("Served")}</button>`
				: `${t.status === "Queued" ? `<button class="btn btn-xs btn-default" data-action="In Progress">${__("Start")}</button>` : ""}
				   <button class="btn btn-xs btn-primary" data-action="Ready">${t.kot_type === "Void" ? __("Seen") : __("Ready")}</button>`;
		return `<div class="rb-ticket rb-ticket--${state} ${t.kot_type === "Void" ? "rb-ticket--void" : ""}" data-name="${e(t.name)}"
				style="--station: ${station && station.color ? station.color : "var(--gray-500)"}">
			<div class="rb-ticket__head">
				<div><b>#${e(t.kot_no)}</b> ${where}${t.covers ? ` · ${t.covers}p` : ""}</div>
				<div class="rb-ticket__timer">${resto.duration(minutes)}</div>
			</div>
			<div class="rb-ticket__meta">${e(t.kitchen_station || __("Kitchen"))}
				${t.kot_type === "Void" ? `<span class="rb-badge rb-badge--void">${__("VOID")}</span>` : ""}
				${t.priority === "Rush" ? `<span class="rb-badge">${__("RUSH")}</span>` : ""}
				${t.status === "In Progress" ? `<span class="rb-badge rb-badge--cooking">${__("COOKING")}</span>` : ""}</div>
			<div class="rb-ticket__items">${items}</div>
			${t.notes ? `<div class="rb-ticket__note">${e(t.notes)}</div>` : ""}
			<div class="rb-ticket__actions">${actions}</div>
		</div>`;
	}

	render() {
		const tickets = this.data.tickets || [];
		const active = tickets.filter((t) => t.status !== "Ready");
		const ready = tickets.filter((t) => t.status === "Ready");
		const late = active.filter((t) => resto.minutes_since(t.fired_on, this.offset) >= this.data.late).length;
		this.$body.find(".rb-kds__summary").html(
			`<span>${__("{0} open tickets", [active.length])}</span>${late ? `<span class="rb-kds__late">${__("{0} late", [late])}</span>` : ""}`
		);
		this.$body.find(".rb-kds__board").html(
			active.length ? active.map((t) => this.ticket_html(t)).join("") : `<div class="rb-kds__empty">${__("All clear. No tickets waiting.")}</div>`
		);
		this.$body.find(".rb-kds__ready").html(ready.map((t) => this.ticket_html(t)).join(""));
		this.$body.find(".rb-kds__ready-head").toggle(ready.length > 0);
	}

	update(name, status) {
		frappe.xcall("resto_book.api.update_ticket", { name, status }).then(() => this.refresh());
	}

	toggle_item($item) {
		const name = $item.closest(".rb-ticket").data("name");
		$item.toggleClass("is-ready");
		frappe.xcall("resto_book.api.toggle_ticket_item", { name, row: $item.data("row") }).then(() => this.refresh());
	}

	full_screen() {
		const el = this.$body[0];
		if (document.fullscreenElement) document.exitFullscreen();
		else if (el.requestFullscreen) el.requestFullscreen();
	}
};
