import frappe
from frappe import _

from resto_book.utils.settings import default_outlet

no_cache = 1


def get_context(context):
	context.title = _("Menu")
	context.outlet = frappe.form_dict.get("outlet") or default_outlet()
	categories = frappe.get_all(
		"Menu Category",
		filters={"is_active": 1, "show_on_digital_menu": 1},
		fields=["name", "description", "color"],
		order_by="display_order asc, name asc",
	)
	items = frappe.get_all(
		"Menu Item",
		filters={"is_active": 1, "show_on_digital_menu": 1},
		fields=[
			"name",
			"item_name",
			"category",
			"price",
			"description",
			"image",
			"available",
			"is_vegetarian",
			"is_vegan",
			"is_gluten_free",
			"is_spicy",
			"allergens",
		],
		order_by="item_name asc",
	)
	for c in categories:
		c["items"] = [i for i in items if i.category == c.name]
	context.categories = [c for c in categories if c["items"]]
	return context
