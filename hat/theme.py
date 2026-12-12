"""The Hatix theme's settings (HAT Settings → Theme), applied to the desk and the login pages.

The look itself is in hat/public/css/hatix-desk.bundle.css and hatix-login.bundle.css. They read
CSS variables whose values come from here: the desk gets them in the boot (hat.bundle.js adds them
to the page), Frappe's web pages in their <style> block. Turned off, the two stylesheets are dropped.
Spec: docs/specs/desk-theme.md
"""

import re

import frappe
from frappe.website.utils import clear_website_cache

DEFAULTS = frappe._dict(
	theme_enabled=1,
	theme_greys="Slate",
	theme_rainbow=1,
	theme_gradient_start="#4f46e5",
	theme_gradient_end="#9333ea",
	theme_accent="#4f46e5",
)
COLOR = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})")
DESK_CSS = "hatix-desk.bundle.css"
WEB_CSS = "hatix-login.bundle.css"

# The website's slate, in place of Frappe's neutral greys (light mode only).
SLATE = {
	"--gray-50": "#f8fafc",
	"--gray-100": "#f1f5f9",
	"--gray-200": "#e2e8f0",
	"--gray-300": "#cbd5e1",
	"--gray-400": "#94a3b8",
	"--gray-500": "#64748b",
	"--gray-600": "#475569",
	"--gray-700": "#334155",
	"--gray-800": "#1e293b",
	"--gray-900": "#0f172a",
	"--primary": "#0f172a",
	"--primary-color": "#0f172a",
	"--btn-primary": "#0f172a",
	"--heading-color": "#0f172a",
	"--text-color": "#1e293b",
	"--text-muted": "#475569",
	"--text-light": "#64748b",
	"--subtle-accent": "#f8fafc",
	"--subtle-fg": "#f1f5f9",
	"--sidebar-select-color": "#f1f5f9",
	"--control-bg": "#f1f5f9",
	"--control-bg-on-gray": "#e2e8f0",
	"--input-disabled-bg": "#e2e8f0",
	"--btn-default-bg": "#f1f5f9",
	"--btn-default-hover-bg": "#e2e8f0",
	"--border-color": "#e2e8f0",
	"--dark-border-color": "#cbd5e1",
}
LIGHT = ':root:not([data-theme="dark"]), [data-theme="light"]'


def get_theme() -> frappe._dict:
	"""The theme settings, with the defaults for anything empty or not a colour."""
	theme = frappe._dict(DEFAULTS)
	# Read from the database: the desk caches the result in the boot, and a cached HAT Settings
	# could still hold the theme from before a save.
	settings = frappe._dict(frappe.db.get_singles_dict("HAT Settings", cast=True) or {})
	for key, default in DEFAULTS.items():
		value = settings.get(key)
		if key.startswith("theme_gradient") or key == "theme_accent":
			value = value if value and COLOR.fullmatch(value) else default
		elif key == "theme_greys":
			value = value if value in ("Slate", "Neutral") else default
		elif value is None:
			value = default
		theme[key] = value
	return theme


def theme_css(theme=None) -> str:
	"""The CSS variables for these settings. Values are checked colours, so they're safe in CSS."""
	theme = theme or get_theme()
	variables = {
		"--hx-start": theme.theme_gradient_start,
		"--hx-end": theme.theme_gradient_end,
		"--hx-accent": theme.theme_accent,
		"--hx-rainbow-display": "block" if theme.theme_rainbow else "none",
	}
	css = ":root{" + "".join(f"{k}:{v};" for k, v in variables.items()) + "}"
	if theme.theme_greys == "Slate":
		css += LIGHT + "{" + "".join(f"{k}:{v};" for k, v in SLATE.items()) + "}"
	return css


def boot(bootinfo):
	"""boot_session: the desk adds the CSS, or drops the theme's stylesheet (hat.bundle.js)."""
	theme = get_theme()
	bootinfo["hat_theme"] = {
		"enabled": bool(theme.theme_enabled),
		"css": theme_css(theme) if theme.theme_enabled else "",
		"stylesheet": DESK_CSS,
	}


def update_website_context(context):
	"""update_website_context hook, for Frappe's web pages such as /login (the Hatix website in
	hat/www has its own <head> and doesn't use these)."""
	theme = get_theme()
	if not theme.theme_enabled:
		context.web_include_css = [css for css in context.get("web_include_css") or [] if css != WEB_CSS]
		return
	# Added to the page's own <style> block: the login page replaces the head_include block.
	context.colocated_css = (context.get("colocated_css") or "") + theme_css(theme)


def on_settings_update(doc, method=None):
	"""HAT Settings on_update: every user gets the new theme on their next page load."""
	if any(doc.has_value_changed(key) for key in DEFAULTS):
		frappe.cache.delete_key("bootinfo")
		clear_website_cache()
