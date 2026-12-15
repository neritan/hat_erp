# Copyright (c) 2026, HAT and Contributors
# See license.txt

"""Albanian (sq) translations: HAT's own labels (locale/sq.po) and the Frappe/ERPNext
labels hotels and distributors see (translations/sq.csv)."""

import csv
import re
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase
from frappe.translate import get_translations_from_csv

APP = Path(frappe.get_app_path("hat"))
PLACEHOLDER = re.compile(r"\{\d*\}|<[^>]+>|%s")


class TestAlbanianTranslations(IntegrationTestCase):
	def tearDown(self):
		frappe.local.lang = "en"

	def test_csv_rows_keep_placeholders(self):
		with open(APP / "translations" / "sq.csv", encoding="utf-8") as f:
			rows = list(csv.reader(f))
		self.assertGreater(len(rows), 1000)
		for row in rows:
			source, translation = row[0], row[1]
			self.assertTrue(translation, source)
			self.assertEqual(
				sorted(PLACEHOLDER.findall(source)), sorted(PLACEHOLDER.findall(translation)), source
			)

	def test_po_entries_keep_placeholders(self):
		from babel.messages.pofile import read_po

		with open(APP / "locale" / "sq.po", "rb") as f:
			catalog = read_po(f)
		for message in catalog:
			if message.id and message.string:
				self.assertEqual(
					sorted(PLACEHOLDER.findall(message.id)),
					sorted(PLACEHOLDER.findall(message.string)),
					message.id,
				)

	def test_core_labels_resolve_in_albanian(self):
		self.assertEqual(get_translations_from_csv("sq", "hat").get("Save"), "Ruaj")
		frappe.local.lang = "sq"
		self.assertEqual(frappe._("Save"), "Ruaj")
		self.assertEqual(frappe._("Item Group"), "Grupi i artikujve")
		self.assertEqual(frappe._("Add Tags", context="Button in list view actions menu"), "Shto etiketa")

	def test_english_is_unchanged(self):
		frappe.local.lang = "en"
		self.assertEqual(frappe._("Save"), "Save")
