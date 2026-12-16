import frappe

from hat.clients import get_client_options
from hat.website import page_context


def get_context(context):
	page_context(context, "join")
	context.join_as = "distributor" if frappe.form_dict.get("as") == "distributor" else "client"
	context.client_options = get_client_options()
