// Restaurant POS: touch-friendly order taking for dine-in, takeaway and delivery.
// Every change is saved as a draft order (the server prices it), new dishes go to the kitchen in rounds,
// and the bill is settled with split payments, tips and cash change.
frappe.pages["resto-pos"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: __("Restaurant POS"), single_column: true });
	wrapper.pos = new resto.POS(page);
};

frappe.pages["resto-pos"].on_page_show = function (wrapper) {
	const options = frappe.route_options || {};
	frappe.route_options = null;
	wrapper.pos && wrapper.pos.show(options);
};

frappe.pages["resto-pos"].on_page_hide = function (wrapper) {
	wrapper.pos && wrapper.pos.hide();
};

frappe.provide("resto");

resto.POS = class POS {
	constructor(page) {
		this.page = page;
		this.data = null;
		this.category = null;
		this.search = "";
		this.tmp = 0;
		this.reset_order();
		page.set_primary_action(__("Pay"), () => this.pay());
		page.set_secondary_action(__("Send to Kitchen"), () => this.send());
		page.add_menu_item(__("New Order"), () => this.new_order());
		page.add_menu_item(__("Floor Plan"), () => frappe.set_route("resto-floor-plan"));
		page.add_menu_item(__("Kitchen Display"), () => frappe.set_route("resto-kitchen-display"));
		page.add_menu_item(__("Print Bill"), () => this.print_bill());
		page.add_menu_item(__("Void Order"), () => this.void_order());
		this.$body = $(`<div class="rb-pos">
			<div class="rb-pos__menu">
				<div class="rb-pos__toolbar">
					<input type="search" class="form-control rb-pos__search" placeholder="${__("Search dishes")}">
					<select class="form-control rb-pos__open"></select>
				</div>
				<div class="rb-pos__categories"></div>
				<div class="rb-pos__items"></div>
			</div>
			<div class="rb-pos__order">
				<div class="rb-pos__header"></div>
				<div class="rb-pos__lines"></div>
				<div class="rb-pos__totals"></div>
				<div class="rb-pos__buttons">
					<button class="btn btn-default" data-do="discount">${__("Discount")}</button>
					<button class="btn btn-default" data-do="note">${__("Order Note")}</button>
					<button class="btn btn-default" data-do="send">${__("Send")}</button>
					<button class="btn btn-primary" data-do="pay">${__("Pay")}</button>
				</div>
			</div>
		</div>`).appendTo(page.main);
		this.bind();
	}

	// ------------------------------------------------------------ state
	reset_order() {
		this._dirty_since_save = false;
		this.order = {
			name: null,
			order_type: "Dine-in",
			order_channel: null,
			table: null,
			covers: 2,
			customer_name: "",
			customer_phone: "",
			delivery_address: "",
			notes: "",
			discount_type: "Percent",
			discount_value: 0,
			discount_reason: "",
			tip_amount: 0,
			items: [],
		};
	}

	show(options) {
		frappe.realtime.on("resto_menu_update", (this._on_menu = () => this.load(true)));
		this.load().then(() => {
			if (options.order) this.open(options.order);
			else if (options.table) {
				const table = this.data.tables.find((t) => t.name === options.table);
				if (table && table.current_order) this.open(table.current_order);
				else {
					this.reset_order();
					this.order.table = options.table;
					this.render_order();
				}
			}
		});
	}

	hide() {
		if (this._on_menu) frappe.realtime.off("resto_menu_update", this._on_menu);
	}

	load(quiet) {
		return frappe.xcall("resto_book.api.get_pos_data", { outlet: this.order.outlet || null }).then((data) => {
			this.data = data;
			this.order.outlet = this.order.outlet || data.outlet;
			this.category = this.category || (data.categories[0] && data.categories[0].name);
			this.render_menu();
			this.render_open_orders();
			if (!quiet) this.render_order();
		});
	}

	open(name) {
		return frappe.xcall("resto_book.api.get_order", { name }).then((doc) => {
			if (doc.docstatus !== 0) {
				frappe.set_route("Form", "Restaurant Order", name);
				return;
			}
			this.set_doc(doc);
		});
	}

	set_doc(doc) {
		this._dirty_since_save = false;
		this.order = doc;
		this.order.items = (doc.items || []).map((r) => ({ ...r }));
		this.render_order();
		this.render_open_orders();
	}

	new_order() {
		if (this._saving) return;
		this.reset_order();
		this.order.outlet = this.data && this.data.outlet;
		this.render_order();
	}

	// ------------------------------------------------------------ events
	bind() {
		this.$body.on("input", ".rb-pos__search", (e) => {
			this.search = $(e.target).val().toLowerCase();
			this.render_items();
		});
		this.$body.on("change", ".rb-pos__open", (e) => {
			const name = $(e.target).val();
			if (name) this.open(name);
			else this.new_order();
		});
		this.$body.on("click", ".rb-pos__category", (e) => {
			this.category = $(e.currentTarget).data("name");
			this.search = "";
			this.$body.find(".rb-pos__search").val("");
			this.render_menu();
		});
		this.$body.on("click", ".rb-pos__item:not(.is-sold-out)", (e) => this.add_item($(e.currentTarget).data("name")));
		this.$body.on("click", "[data-qty]", (e) => {
			const $line = $(e.currentTarget).closest(".rb-line");
			this.change_qty($line.data("key"), flt($(e.currentTarget).data("qty")));
		});
		this.$body.on("click", "[data-line-note]", (e) => this.line_note($(e.currentTarget).closest(".rb-line").data("key")));
		this.$body.on("click", "[data-do]", (e) => {
			const action = $(e.currentTarget).data("do");
			({ discount: () => this.discount(), note: () => this.order_note(), send: () => this.send(), pay: () => this.pay() })[action]();
		});
		this.$body.on("change", "[data-field]", (e) => {
			const $el = $(e.currentTarget);
			const field = $el.data("field");
			let value = $el.val();
			if (field === "covers") value = cint(value);
			if (field === "order_type") {
				this.order.order_channel = null;
				if (value !== "Dine-in") this.order.table = null;
			}
			this.order[field] = value || null;
			this.render_order();
			this.queue_save();
		});
	}

	// ------------------------------------------------------------ lines
	key(line) {
		return line.name || line._key;
	}

	add_item(menu_item) {
		const item = this.data.items.find((i) => i.name === menu_item);
		if (!item) return;
		if (this.data.with_options.includes(menu_item)) {
			this.options_dialog(item);
			return;
		}
		const same = this.order.items.find((l) => l.menu_item === menu_item && !l.modifier_data && !l.notes && !flt(l.sent_qty));
		if (same) same.qty = flt(same.qty) + 1;
		else this.order.items.push(this.new_line(item));
		this.render_order();
		this.queue_save();
	}

	new_line(item, extra = {}) {
		const channel = this.data.channels.find((c) => c.name === this.order.order_channel);
		const rate = flt(item.price) * (1 + flt(channel ? channel.price_markup_percent : 0) / 100);
		return { _key: `tmp-${++this.tmp}`, menu_item: item.name, item_name: item.item_name, qty: 1, rate, modifier_amount: 0, sent_qty: 0, kot_status: "Not Sent", ...extra };
	}

	change_qty(key, delta) {
		const line = this.order.items.find((l) => this.key(l) === key);
		if (!line) return;
		const qty = Math.max(0, flt(line.qty) + delta);
		if (qty < flt(line.sent_qty) && !line.void_reason) {
			frappe.prompt(
				[{ fieldname: "reason", fieldtype: "Data", label: __("Void reason"), reqd: 1 }],
				(v) => {
					line.void_reason = v.reason;
					line.qty = qty;
					this.render_order();
					this.queue_save(0);
				},
				__("{0} is already with the kitchen", [line.item_name]),
				__("Void")
			);
			return;
		}
		line.qty = qty;
		if (!qty && !flt(line.sent_qty)) this.order.items = this.order.items.filter((l) => l !== line);
		this.render_order();
		this.queue_save();
	}

	line_note(key) {
		const line = this.order.items.find((l) => this.key(l) === key);
		if (!line) return;
		frappe.prompt(
			[{ fieldname: "notes", fieldtype: "Data", label: __("Kitchen note"), default: line.notes || "" }],
			(v) => {
				line.notes = v.notes;
				this.render_order();
				this.queue_save(0);
			},
			line.item_name,
			__("Save")
		);
	}

	options_dialog(item) {
		frappe.xcall("resto_book.api.get_item_options", { menu_item: item.name, order_channel: this.order.order_channel }).then((opts) => {
			const chosen = {};
			opts.defaults.forEach((d) => (chosen[d.group] = [...(chosen[d.group] || []), d.option]));
			const d = new frappe.ui.Dialog({
				title: item.item_name,
				fields: [
					{ fieldname: "groups", fieldtype: "HTML" },
					{ fieldname: "notes", fieldtype: "Data", label: __("Kitchen note") },
					{ fieldname: "qty", fieldtype: "Int", label: __("Quantity"), default: 1 },
				],
				primary_action_label: __("Add"),
				primary_action: (values) => {
					for (const g of opts.groups) {
						const n = (chosen[g.group] || []).length;
						if (n < g.min) return frappe.msgprint(__("{0}: choose at least {1}", [g.group, g.min]));
						if (g.max && n > g.max) return frappe.msgprint(__("{0}: choose at most {1}", [g.group, g.max]));
					}
					const data = [];
					let extra = 0;
					const labels = [];
					opts.groups.forEach((g) =>
						(chosen[g.group] || []).forEach((option) => {
							data.push({ group: g.group, option });
							labels.push(option);
							extra += flt((g.options.find((o) => o.option === option) || {}).price_delta);
						})
					);
					this.order.items.push(
						this.new_line(item, {
							rate: opts.rate,
							qty: cint(values.qty) || 1,
							notes: values.notes,
							modifier_data: data.length ? JSON.stringify(data) : "",
							modifiers: labels.join(", "),
							modifier_amount: extra,
						})
					);
					d.hide();
					this.render_order();
					this.queue_save(0);
				},
			});
			const $groups = d.fields_dict.groups.$wrapper;
			const draw = () =>
				$groups.html(
					opts.groups
						.map(
							(g) => `<div class="rb-options">
							<div class="rb-options__head">${resto.escape(g.group)}
								<small>${g.min ? __("required") : __("optional")}${g.max ? ` · ${__("up to {0}", [g.max])}` : ""}</small></div>
							${g.options
								.map(
									(o) => `<button type="button" class="btn btn-sm ${(chosen[g.group] || []).includes(o.option) ? "btn-primary" : "btn-default"}"
										data-group="${resto.escape(g.group)}" data-option="${resto.escape(o.option)}">${resto.escape(o.option)}
										${flt(o.price_delta) ? `<small>${flt(o.price_delta) > 0 ? "+" : ""}${resto.money(o.price_delta)}</small>` : ""}</button>`
								)
								.join("")}
						</div>`
						)
						.join("")
				);
			$groups.on("click", "[data-option]", (e) => {
				const group = $(e.currentTarget).data("group");
				const option = String($(e.currentTarget).data("option"));
				const g = opts.groups.find((x) => x.group === group);
				let list = chosen[group] || [];
				if (list.includes(option)) list = list.filter((x) => x !== option);
				else if (g.max === 1) list = [option];
				else list = [...list, option];
				chosen[group] = list;
				draw();
			});
			draw();
			d.show();
		});
	}

	discount() {
		const d = new frappe.ui.Dialog({
			title: __("Discount"),
			fields: [
				{ fieldname: "discount_type", fieldtype: "Select", label: __("Type"), options: "Percent\nAmount", default: this.order.discount_type || "Percent" },
				{ fieldname: "discount_value", fieldtype: "Float", label: __("Discount"), default: this.order.discount_value || 0 },
				{ fieldname: "discount_reason", fieldtype: "Data", label: __("Reason"), default: this.order.discount_reason || "" },
			],
			primary_action_label: __("Apply"),
			primary_action: (v) => {
				Object.assign(this.order, v);
				d.hide();
				this.render_order();
				this.queue_save(0);
			},
		});
		d.show();
	}

	order_note() {
		frappe.prompt(
			[{ fieldname: "notes", fieldtype: "Small Text", label: __("Order note (allergies, timing...)"), default: this.order.notes || "" }],
			(v) => {
				this.order.notes = v.notes;
				this.queue_save(0);
			},
			__("Order Note"),
			__("Save")
		);
	}

	// ------------------------------------------------------------ server
	payload() {
		const o = this.order;
		return {
			name: o.name,
			outlet: o.outlet,
			order_type: o.order_type,
			order_channel: o.order_channel,
			table: o.table,
			covers: o.covers,
			customer_name: o.customer_name,
			customer_phone: o.customer_phone,
			delivery_address: o.delivery_address,
			notes: o.notes,
			discount_type: o.discount_type,
			discount_value: o.discount_value,
			discount_reason: o.discount_reason,
			tip_amount: o.tip_amount,
			items: o.items.map((l) => ({ name: l.name, menu_item: l.menu_item, qty: l.qty, notes: l.notes, modifier_data: l.modifier_data, void_reason: l.void_reason })),
		};
	}

	queue_save(wait = 700) {
		this._dirty_since_save = true;
		clearTimeout(this._save_timer);
		this._save_timer = setTimeout(() => this.save(), wait);
	}

	save() {
		clearTimeout(this._save_timer);
		if (!this.order.items.length && !this.order.name) return Promise.resolve(null);
		if (this.order.order_type === "Dine-in" && !this.order.table && !this.order.name) {
			this.render_order();
			return Promise.resolve(null);
		}
		if (this._saving) return this._saving.then(() => this.save());
		this._saving = frappe
			.xcall("resto_book.api.save_order", { order: this.payload() })
			.then((doc) => {
				this.set_doc(doc);
				return doc;
			})
			.finally(() => (this._saving = null));
		return this._saving;
	}

	send() {
		if (!this.order.items.length) return frappe.msgprint(__("Add dishes first."));
		if (this.order.order_type === "Dine-in" && !this.order.table) return frappe.msgprint(__("Choose a table first."));
		clearTimeout(this._save_timer);
		frappe.xcall("resto_book.api.send_order", { order: this.payload() }).then((r) => {
			this.set_doc(r.order);
			frappe.show_alert({ message: __("{0} ticket(s) sent to the kitchen", [r.tickets.length]), indicator: "green" });
		});
	}

	pay() {
		if (!this.data.can_bill) return frappe.msgprint(__("Ask a cashier to take the payment."));
		if (!this.order.items.length) return frappe.msgprint(__("Add dishes first."));
		this.save().then(() => {
			if (!this.order.name) return frappe.msgprint(__("Choose a table first."));
			this.payment_dialog();
		});
	}

	payment_dialog() {
		const o = this.order;
		const payments = [];
		const due = () => flt(o.grand_total) + flt(d.get_value("tip_amount"));
		const paid = () => payments.reduce((s, p) => s + flt(p.amount), 0);
		const d = new frappe.ui.Dialog({
			title: __("Payment · {0}", [resto.money(o.grand_total)]),
			fields: [
				{ fieldname: "tip_amount", fieldtype: "Currency", label: __("Tip"), default: flt(o.tip_amount), change: () => draw() },
				{ fieldname: "methods", fieldtype: "HTML" },
				{ fieldname: "rows", fieldtype: "HTML" },
			],
			primary_action_label: __("Close Bill"),
			primary_action: (v) => {
				if (due() - paid() > 0.005) return frappe.msgprint(__("{0} is still to be paid.", [resto.money(due() - paid())]));
				const body = this.payload();
				body.tip_amount = flt(v.tip_amount);
				body.payments = payments.map((p) => ({ payment_method: p.method, amount: p.amount, tendered: p.tendered, reference: p.reference }));
				frappe.xcall("resto_book.api.pay_order", { order: body }).then((doc) => {
					d.hide();
					const change = flt(doc.change_amount);
					frappe.msgprint({
						title: __("Bill closed"),
						indicator: "green",
						message: `${__("Order #{0} is paid.", [doc.order_no || doc.name])}${change ? `<h3>${__("Change: {0}", [resto.money(change)])}</h3>` : ""}`,
						primary_action: { label: __("Print Bill"), action: () => frappe.utils.print("Restaurant Order", doc.name, "RestoBook Guest Bill") },
					});
					this.new_order();
					this.load(true);
				});
			},
		});
		d.fields_dict.methods.$wrapper.html(
			`<div class="rb-pay-methods">${this.data.payment_methods
				.map((m) => `<button type="button" class="btn btn-default" data-method="${resto.escape(m.name)}">${resto.escape(m.name)}</button>`)
				.join("")}</div>`
		);
		d.fields_dict.methods.$wrapper.on("click", "[data-method]", (e) => {
			const method = this.data.payment_methods.find((m) => m.name === $(e.currentTarget).data("method"));
			const remaining = Math.max(due() - paid(), 0);
			if (method.is_cash) {
				frappe.prompt(
					[{ fieldname: "tendered", fieldtype: "Currency", label: __("Cash handed over"), default: remaining, reqd: 1 }],
					(v) => {
						payments.push({ method: method.name, tendered: flt(v.tendered), amount: Math.min(remaining, flt(v.tendered)), is_cash: 1 });
						draw();
					},
					__("Cash"),
					__("Add")
				);
			} else {
				payments.push({ method: method.name, amount: remaining, reference: "" });
				draw();
			}
		});
		const draw = () => {
			const rows = payments
				.map(
					(p, i) => `<div class="rb-pay-row"><span>${resto.escape(p.method)}</span>
					<span>${resto.money(p.amount)}${p.is_cash && flt(p.tendered) > flt(p.amount) ? ` <small>(${__("change {0}", [resto.money(p.tendered - p.amount)])})</small>` : ""}</span>
					<a data-remove="${i}">${__("Remove")}</a></div>`
				)
				.join("");
			const remaining = due() - paid();
			d.fields_dict.rows.$wrapper.html(
				`${rows}<div class="rb-pay-due ${remaining > 0.005 ? "is-due" : "is-paid"}">${
					remaining > 0.005 ? __("Still to pay: {0}", [resto.money(remaining)]) : __("Paid in full")
				}</div>`
			);
		};
		d.fields_dict.rows.$wrapper.on("click", "[data-remove]", (e) => {
			payments.splice(cint($(e.currentTarget).data("remove")), 1);
			draw();
		});
		draw();
		d.show();
	}

	print_bill() {
		if (!this.order.name) return frappe.msgprint(__("Save the order first."));
		this.save().then(() => frappe.utils.print("Restaurant Order", this.order.name, "RestoBook Guest Bill"));
	}

	void_order() {
		if (!this.order.name) return this.new_order();
		frappe.prompt(
			[{ fieldname: "reason", fieldtype: "Data", label: __("Reason"), reqd: 1 }],
			(v) =>
				frappe
					.call("run_doc_method", { dt: "Restaurant Order", dn: this.order.name, method: "void_order", args: JSON.stringify({ reason: v.reason }) })
					.then(() => {
						frappe.show_alert({ message: __("Order voided"), indicator: "orange" });
						this.new_order();
						this.load(true);
					}),
			__("Void this order?"),
			__("Void")
		);
	}

	// ------------------------------------------------------------ rendering
	render_menu() {
		if (!this.data) return;
		this.$body.find(".rb-pos__categories").html(
			this.data.categories
				.map(
					(c) => `<button class="rb-pos__category ${c.name === this.category && !this.search ? "is-active" : ""}"
						data-name="${resto.escape(c.name)}" style="--cat: ${c.color || "var(--gray-500)"}">${resto.escape(c.name)}</button>`
				)
				.join("")
		);
		this.render_items();
	}

	render_items() {
		const e = resto.escape;
		const items = this.data.items.filter((i) =>
			this.search ? i.item_name.toLowerCase().includes(this.search) : i.category === this.category
		);
		this.$body.find(".rb-pos__items").html(
			items
				.map(
					(i) => `<div class="rb-pos__item ${i.available ? "" : "is-sold-out"}" data-name="${e(i.name)}">
						${i.image ? `<img src="${encodeURI(i.image)}" loading="lazy" alt="">` : ""}
						<div class="rb-pos__item-name">${e(i.item_name)}</div>
						<div class="rb-pos__item-price">${resto.money(i.price)}
							${i.is_vegetarian ? `<span title="${__("Vegetarian")}">🌿</span>` : ""}${i.is_spicy ? `<span title="${__("Spicy")}">🌶</span>` : ""}
							${this.data.with_options.includes(i.name) ? `<span class="rb-pos__opts">${__("options")}</span>` : ""}</div>
						${i.available ? "" : `<div class="rb-pos__sold">${__("Sold out")}</div>`}
					</div>`
				)
				.join("") || `<div class="text-muted">${__("No dishes here.")}</div>`
		);
	}

	render_open_orders() {
		if (!this.data) return;
		const orders = this.data.open_orders || [];
		this.$body.find(".rb-pos__open").html(
			`<option value="">${__("New order")}</option>` +
				orders
					.map((o) => `<option value="${resto.escape(o.name)}" ${o.name === this.order.name ? "selected" : ""}>${resto.escape(o.title || o.name)} · ${resto.money(o.grand_total)}</option>`)
					.join("")
		);
	}

	render_order() {
		if (!this.data) return;
		const e = resto.escape;
		const o = this.order;
		const types = ["Dine-in", "Takeaway", "Delivery"];
		const channels = this.data.channels.filter((c) => c.order_type === o.order_type);
		const free = this.data.tables.filter((t) => t.status !== "Occupied" || t.name === o.table || t.current_order === o.name);
		this.$body.find(".rb-pos__header").html(`
			<div class="rb-pos__title">${o.name ? e(o.title || o.name) : __("New order")} ${o.name ? resto.pill(o.status) : ""}</div>
			<div class="rb-pos__fields">
				<select class="form-control" data-field="order_type">${types.map((t) => `<option ${t === o.order_type ? "selected" : ""} value="${t}">${__(t)}</option>`).join("")}</select>
				<select class="form-control" data-field="order_channel"><option value="">${__("Channel")}</option>${channels
					.map((c) => `<option ${c.name === o.order_channel ? "selected" : ""} value="${e(c.name)}">${e(c.name)}</option>`)
					.join("")}</select>
				${
					o.order_type === "Dine-in"
						? `<select class="form-control" data-field="table"><option value="">${__("Table")}</option>${free
								.map((t) => `<option ${t.name === o.table ? "selected" : ""} value="${e(t.name)}">${e(t.table_number)} (${t.seats})</option>`)
								.join("")}</select>
						   <input class="form-control" type="number" min="0" data-field="covers" value="${cint(o.covers)}" title="${__("Guests")}">`
						: `<input class="form-control" data-field="customer_name" placeholder="${__("Guest name")}" value="${e(o.customer_name || "")}">
						   <input class="form-control" data-field="customer_phone" placeholder="${__("Phone")}" value="${e(o.customer_phone || "")}">`
				}
			</div>
			${o.order_type === "Delivery" ? `<textarea class="form-control" rows="2" data-field="delivery_address" placeholder="${__("Delivery address")}">${e(o.delivery_address || "")}</textarea>` : ""}`);
		const lines = o.items
			.map((l) => {
				const sent = flt(l.sent_qty) > 0;
				const amount = flt(l.qty) * (flt(l.rate) + flt(l.modifier_amount));
				return `<div class="rb-line ${flt(l.qty) ? "" : "is-void"}" data-key="${e(this.key(l))}">
					<div class="rb-line__qty">
						<button class="btn btn-xs btn-default" data-qty="-1">−</button><b>${flt(l.qty)}</b><button class="btn btn-xs btn-default" data-qty="1">+</button>
					</div>
					<div class="rb-line__name">${e(l.item_name || l.menu_item)}
						${l.modifiers ? `<small>${e(l.modifiers)}</small>` : ""}
						${l.notes ? `<em>${e(l.notes)}</em>` : ""}
						${l.void_reason && flt(l.qty) < flt(l.sent_qty) ? `<em class="text-danger">${__("Void")}: ${e(l.void_reason)}</em>` : ""}</div>
					<div class="rb-line__state">${sent ? resto.pill(l.kot_status) : `<span class="indicator-pill gray">${__("New")}</span>`}
						<a data-line-note title="${__("Kitchen note")}">✎</a></div>
					<div class="rb-line__amount">${resto.money(amount)}</div>
				</div>`;
			})
			.join("");
		this.$body.find(".rb-pos__lines").html(lines || `<div class="rb-pos__empty">${__("Tap a dish to start the order.")}</div>`);
		const s = this.data.settings;
		const t = o.name && !this._dirty_since_save
			? o
			: resto.order_totals(o.items, {
					discount_type: o.discount_type,
					discount_value: o.discount_value,
					service_charge_percent: s.service_charge_percent,
					apply_service: s.service_charge_percent > 0 && (s.service_charge_on === "All Orders" || o.order_type === "Dine-in"),
					tax_rate: s.tax_rate,
					prices_include_tax: s.prices_include_tax,
					round_total_to: s.round_total_to,
			  });
		const row = (label, value, cls = "") => (flt(value) || cls ? `<div class="rb-total ${cls}"><span>${label}</span><span>${resto.money(value)}</span></div>` : "");
		this.$body.find(".rb-pos__totals").html(
			row(__("Items"), t.items_total) +
				(flt(t.discount_amount) ? row(__("Discount"), -flt(t.discount_amount)) : "") +
				row(__("Service charge"), t.service_charge) +
				row(`${s.tax_label}${s.prices_include_tax ? ` (${__("included")})` : ""}`, t.tax_amount) +
				row(__("Rounding"), t.rounding_adjustment) +
				row(__("Total"), t.grand_total, "rb-total--grand")
		);
	}

};
