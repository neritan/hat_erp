import unittest
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from hat import theme


def with_settings(**values):
	return patch("hat.theme.frappe.db.get_singles_dict", return_value=values)


class TestTheme(unittest.TestCase):
	def test_defaults_are_the_website_colours(self):
		with with_settings():
			settings = theme.get_theme()
		self.assertEqual(settings, theme.DEFAULTS)
		css = theme.theme_css(settings)
		self.assertIn("--hx-start:#4f46e5;", css)
		self.assertIn("--hx-end:#9333ea;", css)
		self.assertIn("--hx-rainbow-display:block;", css)
		self.assertIn("--gray-900:#0f172a;", css)

	def test_settings_change_the_css(self):
		with with_settings(
			theme_gradient_start="#0EA5E9",
			theme_gradient_end="#0ea5e9",
			theme_accent="#123",
			theme_rainbow=0,
			theme_greys="Neutral",
		):
			css = theme.theme_css()
		self.assertIn("--hx-start:#0EA5E9;", css)
		self.assertIn("--hx-accent:#123;", css)
		self.assertIn("--hx-rainbow-display:none;", css)
		self.assertNotIn("--gray-900", css)

	def test_anything_but_a_colour_falls_back_to_the_default(self):
		with with_settings(theme_gradient_start="red;}</style><script>", theme_accent="", theme_greys="Pink"):
			settings = theme.get_theme()
		self.assertEqual(settings.theme_gradient_start, "#4f46e5")
		self.assertEqual(settings.theme_accent, "#4f46e5")
		self.assertEqual(settings.theme_greys, "Slate")

	def test_login_pages_get_the_colours(self):
		context = frappe._dict(web_include_css=[theme.WEB_CSS], colocated_css=".page{}")
		with with_settings(theme_accent="#ff0000"):
			theme.update_website_context(context)
		self.assertEqual(context.web_include_css, [theme.WEB_CSS])
		self.assertTrue(context.colocated_css.startswith(".page{}:root{"))
		self.assertIn("--hx-accent:#ff0000;", context.colocated_css)

	def test_turned_off(self):
		context = frappe._dict(web_include_css=["other.css", theme.WEB_CSS])
		bootinfo = frappe._dict()
		with with_settings(theme_enabled=0):
			theme.update_website_context(context)
			theme.boot(bootinfo)
		self.assertEqual(context.web_include_css, ["other.css"])
		self.assertFalse(context.get("colocated_css"))
		self.assertEqual(bootinfo.hat_theme, {"enabled": False, "css": "", "stylesheet": theme.DESK_CSS})

	def test_desk_gets_the_colours_in_the_boot(self):
		bootinfo = frappe._dict()
		with with_settings(theme_gradient_end="#000000"):
			theme.boot(bootinfo)
		self.assertTrue(bootinfo.hat_theme["enabled"])
		self.assertIn("--hx-end:#000000;", bootinfo.hat_theme["css"])


class TestThemeSettings(IntegrationTestCase):
	def test_changing_the_theme_in_settings_saves(self):
		"""Saving a theme change clears the caches (it used to fail: frappe.clear_website_cache does
		not exist, so the save, and installing HAT on a new site, raised AttributeError)."""
		settings = frappe.get_single("HAT Settings")
		before = settings.theme_accent
		settings.theme_accent = "#123456" if before != "#123456" else "#654321"
		with patch("hat.theme.clear_website_cache") as clear:
			settings.save()
		clear.assert_called_once()
		settings.theme_accent = before
		settings.save()
