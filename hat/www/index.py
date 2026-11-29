import frappe

from hat.website import page_context


def get_context(context):
	# Logged-in users keep landing in the desk, which opens their workspace, as before the website.
	if frappe.session.user != "Guest":
		frappe.local.flags.redirect_location = "/desk"
		# 302, not Frappe's default 301: browsers keep a 301, so after logging out "/" would
		# still send them to the desk.
		redirect = frappe.Redirect()
		redirect.http_status_code = 302
		raise redirect
	page_context(context, "home")
