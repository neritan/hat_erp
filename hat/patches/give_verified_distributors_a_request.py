"""HAT-131: distributors ticked as verified by hand get an approved verification request and an end
date a year after this release, so the badge expires and is renewed like any other."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils import add_years, now_datetime, today

from hat.install import get_custom_fields, set_verification_defaults


def execute():
	# The Supplier fields come with after_migrate, which runs after the patches
	set_verification_defaults()
	create_custom_fields(get_custom_fields(), update=True)
	until = add_years(today(), 1)
	for supplier in frappe.get_all(
		"Supplier",
		filters={"hat_verified": 1, "hat_verification_request": ("is", "not set")},
		fields=["name", "supplier_name"],
	):
		request = frappe.get_doc(
			{
				"doctype": "HATix Verification Request",
				"distributor": supplier.name,
				"distributor_name": supplier.supplier_name,
				"request_type": "New",
				"status": "Approved",
				"verified_until": until,
				"reviewed_by": "Administrator",
				"reviewed_on": now_datetime(),
			}
		)
		# Created as it is: the checks were done before this process existed
		request.flags.hat_action = True
		request.insert(ignore_permissions=True)
		request.add_comment("Comment", "Verified before this process existed (HAT-131).")
		frappe.db.set_value(
			"Supplier",
			supplier.name,
			{"hat_verified_until": until, "hat_verification_request": request.name},
			update_modified=False,
		)
