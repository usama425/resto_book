// Shared desk helpers for RestoBook (loaded on every desk page through app_include_js).
frappe.provide("resto");

resto.STATUS_COLORS = {
	Open: "blue",
	"In Kitchen": "orange",
	Ready: "green",
	Served: "purple",
	Paid: "green",
	Cancelled: "red",
	Queued: "gray",
	"In Progress": "orange",
	Available: "green",
	Occupied: "red",
	Reserved: "blue",
	"Needs Cleaning": "yellow",
	"Out of Service": "gray",
	Requested: "yellow",
	Confirmed: "blue",
	Seated: "green",
	Completed: "gray",
	"No Show": "purple",
	OK: "green",
	Low: "orange",
	Out: "red",
	"Not Sent": "gray",
	Sent: "orange",
};

resto.indicator = function (status, field = "status") {
	return [__(status), resto.STATUS_COLORS[status] || "gray", `${field},=,${status}`];
};

resto.pill = function (text) {
	const color = resto.STATUS_COLORS[text] || "gray";
	return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(__(text || ""))}</span>`;
};

resto.escape = (value) => frappe.utils.escape_html(value == null ? "" : String(value));
resto.money = (value) => format_currency(value || 0);

// Minutes since a server datetime. `offset_ms` = browser clock minus server clock (see clock_offset),
// so screens with a wrong clock or another timezone still show the right waiting times.
resto.clock_offset = (server_now) => (server_now ? Date.now() - moment(server_now).valueOf() : 0);
resto.minutes_since = function (datetime, offset_ms = 0) {
	if (!datetime) return 0;
	return Math.max(0, Math.floor((Date.now() - offset_ms - moment(datetime).valueOf()) / 60000));
};

resto.duration = function (minutes) {
	if (minutes == null) return "";
	return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
};

// Short "new ticket" chime without an audio file
resto.chime = function () {
	try {
		const ctx = resto._audio || (resto._audio = new (window.AudioContext || window.webkitAudioContext)());
		[880, 1320].forEach((freq, i) => {
			const osc = ctx.createOscillator();
			const gain = ctx.createGain();
			osc.frequency.value = freq;
			gain.gain.setValueAtTime(0.0001, ctx.currentTime + i * 0.18);
			gain.gain.exponentialRampToValueAtTime(0.25, ctx.currentTime + i * 0.18 + 0.02);
			gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.18 + 0.16);
			osc.connect(gain).connect(ctx.destination);
			osc.start(ctx.currentTime + i * 0.18);
			osc.stop(ctx.currentTime + i * 0.18 + 0.18);
		});
	} catch (e) {
		// audio is optional
	}
};

// Mirror of resto_book.utils.calculations.order_totals for live totals in the POS (the server decides)
resto.order_totals = function (lines, opts) {
	const round2 = (v) => Math.round((v + Number.EPSILON) * 100) / 100;
	const items_total = round2(lines.reduce((s, l) => s + flt(l.qty) * (flt(l.rate) + flt(l.modifier_amount)), 0));
	let discount = 0;
	if (opts.discount_type === "Amount") discount = Math.min(flt(opts.discount_value), items_total);
	else discount = (items_total * Math.min(flt(opts.discount_value), 100)) / 100;
	discount = round2(discount);
	const subtotal = round2(items_total - discount);
	const service = opts.apply_service ? round2((subtotal * flt(opts.service_charge_percent)) / 100) : 0;
	const base = subtotal + service;
	const rate = flt(opts.tax_rate);
	let tax = 0;
	let total = 0;
	if (opts.prices_include_tax) {
		tax = rate ? round2((base * rate) / (100 + rate)) : 0;
		total = round2(base);
	} else {
		tax = round2((base * rate) / 100);
		total = round2(base + tax);
	}
	let grand = total;
	if (flt(opts.round_total_to) > 0) grand = round2(Math.round(total / opts.round_total_to) * opts.round_total_to);
	return { items_total, discount_amount: discount, service_charge: service, tax_amount: tax, rounding_adjustment: round2(grand - total), grand_total: grand };
};

// Instant pop-up for RestoBook notifications (published by resto_book.utils.notify)
$(document).on("app_ready", function () {
	if (!frappe.realtime || resto._listening) return;
	resto._listening = true;
	frappe.realtime.on("resto_alert", (data) => {
		const link =
			data.doctype && data.name
				? ` <a href="/desk/${frappe.router.slug(data.doctype)}/${encodeURIComponent(data.name)}">${__("Open")}</a>`
				: "";
		frappe.show_alert({ message: frappe.utils.escape_html(data.subject) + link, indicator: "green" }, 12);
	});
});
