app_name = "resto_book"
app_title = "RestoBook"
app_publisher = "Usama Abdullah"
app_description = "Restaurant and cloud kitchen operations on Frappe: touch POS with table service, real-time kitchen display, recipe costing with ingredient stock deduction, online table reservations, wastage and stock counts, and day closing with cash reconciliation (ERPNext optional)"
app_email = "uabdullah425@gmail.com"
app_license = "MIT"
required_apps = ["frappe"]

add_to_apps_screen = [
	{
		"name": "resto_book",
		"logo": "/assets/resto_book/images/restobook-logo.svg",
		"title": "RestoBook",
		"route": "/desk/restobook",
		"has_permission": "resto_book.utils.permissions.has_app_permission",
	}
]

# Assets
app_include_css = "/assets/resto_book/css/resto_book.css"
app_include_js = "/assets/resto_book/js/resto_book.js"
web_include_css = "/assets/resto_book/css/resto_book_web.css"

# Installation
after_install = "resto_book.install.after_install"
after_migrate = "resto_book.install.after_migrate"
before_uninstall = "resto_book.install.before_uninstall"
before_tests = "resto_book.install.before_tests"

# Cancelled stock movements stay as history; they must not stop a cancelled document from being deleted
ignore_links_on_delete = ["Ingredient Ledger Entry"]

# Optional ERPNext accounting: a cancelled / deleted Journal Entry frees its Day Closing
doc_events = {
	"Journal Entry": {
		"on_cancel": "resto_book.utils.accounting.on_journal_entry_cancel",
		"on_trash": "resto_book.utils.accounting.on_journal_entry_trash",
	},
}

scheduler_events = {
	"cron": {
		# confirmed bookings whose guests never came
		"*/15 * * * *": ["resto_book.tasks.mark_no_shows"],
	},
	"daily": [
		"resto_book.tasks.refresh_costs",
		"resto_book.tasks.send_reservation_reminders",
		"resto_book.tasks.close_stale_tickets",
		"resto_book.tasks.remind_day_closing",
	],
}

jinja = {
	"methods": [
		"resto_book.utils.jinja.get_outlet",
		"resto_book.utils.jinja.get_resto_settings",
	],
}
