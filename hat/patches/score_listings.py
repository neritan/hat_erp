import frappe


def execute():
	"""Give existing listings their product kind and completeness (docs/specs/listing-facts-insights.md)."""
	from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

	from hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing import (
		get_completeness,
		get_product_kind,
	)
	from hat.install import get_custom_fields, set_product_kinds

	create_custom_fields({"Item Group": get_custom_fields()["Item Group"]}, update=True)
	set_product_kinds()
	for name in frappe.get_all("HAT Listing", pluck="name"):
		doc = frappe.get_doc("HAT Listing", name)
		doc.product_kind = get_product_kind(doc.item_group)
		doc.db_set(
			{"product_kind": doc.product_kind, "completeness": get_completeness(doc)["score"]},
			update_modified=False,
		)
