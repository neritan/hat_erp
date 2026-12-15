# Copyright (c) 2026, HAT and Contributors
# See license.txt

"""HAT-132: Construction & Renovation categories and their commission rate."""

import frappe
from frappe.tests import IntegrationTestCase

from hat.patches import add_construction_categories as patch
from hat.setup.catalogue import CATALOGUE

LEAVES = list(CATALOGUE[patch.CATEGORY])


class TestConstructionCategories(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.savepoint("hat_cr_test")

	def tearDown(self):
		frappe.db.rollback(save_point="hat_cr_test")
		super().tearDown()

	def test_categories_exist_under_the_new_group(self):
		patch.execute()
		self.assertEqual(len(LEAVES), 7)
		for name in LEAVES:
			self.assertEqual(
				frappe.db.get_value("Item Group", name, ["parent_item_group", "is_group"]),
				(patch.CATEGORY, 0),
			)

	def test_rate_is_added_once_and_a_staff_rate_is_kept(self):
		settings = frappe.get_single("HAT Settings")
		settings.set(
			"category_commissions",
			[r for r in settings.category_commissions if r.item_group != patch.CATEGORY],
		)
		settings.save(ignore_permissions=True)
		patch.execute()
		patch.execute()
		rows = [
			r
			for r in frappe.get_single("HAT Settings").category_commissions
			if r.item_group == patch.CATEGORY
		]
		self.assertEqual([r.commission_rate for r in rows], [6])

		frappe.db.set_value("HAT Category Commission", rows[0].name, "commission_rate", 7)
		patch.execute()
		rows = [
			r
			for r in frappe.get_single("HAT Settings").category_commissions
			if r.item_group == patch.CATEGORY
		]
		self.assertEqual([r.commission_rate for r in rows], [7])
