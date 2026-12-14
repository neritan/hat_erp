"""HAT-131: the HAT Verification Request DocType is now HATix Verification Request. Sites that
already have it keep their requests (table, links on the Supplier, comments and versions)."""

import frappe

OLD, NEW = "HAT Verification Request", "HATix Verification Request"


def execute():
	if frappe.db.exists("DocType", OLD) and not frappe.db.exists("DocType", NEW):
		frappe.rename_doc("DocType", OLD, NEW, force=True)
