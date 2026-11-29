import frappe

from hat.website import page_context


def get_context(context):
	page_context(context, "join")
	context.join_as = "distributor" if frappe.form_dict.get("as") == "distributor" else "hotel"
