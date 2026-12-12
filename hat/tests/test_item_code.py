# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase

from hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing import next_item_code

PREFIX = "_Test HAT Item Code"


def make_item(item_group, item_name, item_code=None):
	return frappe.get_doc(
		{
			"doctype": "Item",
			"item_code": item_code,
			"item_name": item_name,
			"item_group": item_group,
			"stock_uom": "Nos",
			"is_stock_item": 0,
		}
	).insert()


class TestItemCode(IntegrationTestCase):
	"""Items made in the Item form are numbered like imported ones: HAT-<category>-0001."""

	def setUp(self):
		frappe.set_user("Administrator")

	def test_empty_code_gets_the_next_in_its_category(self):
		for group, prefix in (("Kafe", "HAT-FB-"), ("Rezervo Artistin", "HAT-SV-")):
			expected = next_item_code(group)
			self.assertTrue(expected.startswith(prefix), expected)
			item = make_item(group, f"{PREFIX} {group}")
			self.assertEqual(item.name, expected)
			self.assertEqual(item.item_code, expected)
			self.assertEqual(next_item_code(group), f"{prefix}{int(expected.removeprefix(prefix)) + 1:04d}")

	def test_blank_code_counts_as_empty(self):
		expected = next_item_code("Kafe")
		self.assertEqual(make_item("Kafe", f"{PREFIX} blank", "  ").name, expected)

	def test_typed_code_is_kept(self):
		item = make_item("Kafe", f"{PREFIX} typed", f"{PREFIX} OWN-1")
		self.assertEqual(item.name, f"{PREFIX} OWN-1")

	def test_item_code_is_optional_in_the_form(self):
		field = frappe.get_meta("Item").get_field("item_code")
		self.assertFalse(field.reqd)
		self.assertIn("HAT-FB-0001", field.description)

	def test_item_code_stays_optional_after_saving_stock_settings(self):
		"""ERPNext makes Item Code required again whenever Stock Settings are saved."""
		frappe.get_single("Stock Settings").save()
		self.assertFalse(frappe.get_meta("Item").get_field("item_code").reqd)
