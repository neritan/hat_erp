# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase

from hat.install import BACK_OFFICE_PERMLEVEL, BACK_OFFICE_TABS
from hat.tests.test_cart import make_distributor, make_hotel, make_user

PREFIX = "_Test HAT Back Office"
EMAIL = PREFIX.lower().replace(" ", ".")


def tab_fields(doctype, tab):
	fields, inside = [], False
	for field in frappe.get_meta(doctype).fields:
		if field.fieldtype == "Tab Break":
			inside = field.fieldname == tab
		if inside:
			fields.append(field)
	return fields


def details_tab(doctype):
	"""Fields of the form's Details tab. Frappe 17 opens with it (no Tab Break before its fields);
	Frappe 16 has an Overview tab first, then the details_tab break."""
	fields, tab = [], "details_tab"
	for field in frappe.get_meta(doctype).fields:
		if field.fieldtype == "Tab Break":
			tab = field.fieldname
		elif tab == "details_tab":
			fields.append(field.fieldname)
	return fields


class TestBackOfficeTabs(IntegrationTestCase):
	"""Distributors and hotels don't see or change the accounting and ERP tabs of their own Supplier /
	Customer form, except the NIPT, which is moved to the Details tab."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.distributor = make_distributor(f"{PREFIX} Distributor")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.users = {
			"Supplier": make_user(f"{EMAIL}.distributor@example.com", "Distributor", cls.distributor),
			"Customer": make_user(f"{EMAIL}.hotel@example.com", "Hotel", cls.hotel),
		}
		cls.records = {"Supplier": cls.distributor, "Customer": cls.hotel}
		cls.staff = make_user(f"{EMAIL}.staff@example.com", "HAT Staff")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_tabs_are_back_office_only(self):
		for doctype, tabs in BACK_OFFICE_TABS.items():
			for tab in tabs:
				fields = tab_fields(doctype, tab)
				self.assertTrue(fields, f"{doctype}: {tab}")
				for field in fields:
					self.assertEqual(
						field.permlevel, BACK_OFFICE_PERMLEVEL, f"{doctype} {tab}: {field.fieldname}"
					)

	def test_nipt_and_distributor_details_on_the_details_tab(self):
		for fieldname in (
			"tax_id",
			"hat_distributor_section",
			"hat_categories",
			"hat_coverage",
			"hat_minimum_order",
		):
			self.assertIn(fieldname, details_tab("Supplier"))
		self.assertIn("tax_id", details_tab("Customer"))
		for doctype in BACK_OFFICE_TABS:
			field = frappe.get_meta(doctype).get_field("tax_id")
			self.assertEqual(field.permlevel, 0)
			self.assertEqual(field.label, "NIPT")

	def test_own_record_keeps_nipt_but_not_back_office_fields(self):
		for doctype, user in self.users.items():
			frappe.set_user(user)
			self.assertNotIn(BACK_OFFICE_PERMLEVEL, frappe.get_meta(doctype).get_permlevel_access("read"))
			doc = frappe.get_doc(doctype, self.records[doctype])
			doc.update({"tax_id": "L00000000X", "is_frozen": 1, "tax_category": "_Test HAT none"})
			doc.save()
			frappe.set_user("Administrator")
			saved = frappe.db.get_value(
				doctype, doc.name, ["tax_id", "is_frozen", "tax_category"], as_dict=True
			)
			self.assertEqual(saved.tax_id, "L00000000X", doctype)
			self.assertFalse(saved.is_frozen, doctype)
			self.assertFalse(saved.tax_category, doctype)

	def test_staff_can_change_them(self):
		frappe.set_user(self.staff)
		for doctype, name in self.records.items():
			doc = frappe.get_doc(doctype, name)
			doc.is_frozen = 1
			doc.save()
			self.assertEqual(frappe.db.get_value(doctype, name, "is_frozen"), 1, doctype)
