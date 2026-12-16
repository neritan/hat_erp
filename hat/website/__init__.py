"""The public Hatix website: pages under hat/www, text in hat/website/content.py.

Albanian unless the visitor chose English (EN / AL toggle → `preferred_language` cookie, or
`?_lang=en` in a link). The same URL serves both languages, so the pages are never cached.
"""

import re
from functools import cache

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, now_datetime, strip_html, validate_email_address
from markupsafe import Markup

from hat.website.content import CONTENT

LANGUAGES = ("sq", "en")
# The privacy policy promises this: requests that don't lead to an account, and contact messages,
# are deleted after 12 months.
KEEP_DAYS = 365
DEFAULT_LANGUAGE = "sq"

# key: path. The order is the order in the navigation.
NAV = (("hotels", "/hotels"), ("distributors", "/distributors"), ("about", "/about"), ("contact", "/contact"))
LEGAL = (("terms", "/terms"), ("privacy", "/privacy"), ("cookies", "/cookies"))


def get_lang():
	"""The website language: link (?_lang=), then the visitor's choice, then Albanian."""
	for value in (
		frappe.form_dict.get("_lang"),
		frappe.request and frappe.request.cookies.get("preferred_language"),
	):
		value = (value or "").split("-")[0].lower()
		if value in LANGUAGES:
			return value
	return DEFAULT_LANGUAGE


def home_page(user):
	"""get_website_user_home_page hook: guests get the website. Logged-in users get None, so
	Frappe's own default applies (the desk, or their default workspace) after logging in."""
	return "index" if user == "Guest" else None


def resolve_path(path):
	"""website_path_resolver hook: "/" is the website for everyone; other paths as Frappe does."""
	from frappe.website.path_resolver import resolve_path as frappe_resolve_path
	from werkzeug.routing.exceptions import RequestRedirect

	if path.strip("/") in ("", "index", "index.html"):
		frappe.local.path = "index"
		return "index"
	try:
		return frappe_resolve_path(path)
	except RequestRedirect as e:
		# Frappe handles this itself when no app sets the hook; here it becomes a Frappe redirect.
		frappe.flags.redirect_location = e.new_url
		redirect = frappe.Redirect()
		redirect.http_status_code = e.code
		raise redirect from e


def page_context(context, page):
	"""Fill the context every website page needs; `page` is its key in CONTENT."""
	lang = get_lang()
	t = CONTENT[lang]
	settings = frappe.get_cached_doc("HAT Settings")

	context.no_cache = 1
	context.no_breadcrumbs = 1
	context.lang = lang
	context.t = t
	context.page = page
	context.p = t[page]
	context.title = t[page]["title"]
	context.description = t[page].get("description") or t["home"]["description"]
	context.nav = [(t["nav"][key], path) for key, path in NAV]
	context.legal = [(t[key]["title"], path) for key, path in LEGAL]
	context.logged_in = frappe.session.user != "Guest"
	context.contact = {
		"email": settings.get("website_email"),
		"phone": settings.get("website_phone"),
		"address": settings.get("website_address"),
	}
	context.entity = settings.get("legal_entity") or "Hatix"
	context.icon = icon
	context.year = now_datetime().year
	return context


@cache
def _lucide():
	path = frappe.get_app_path("frappe", "public", "icons", "lucide", "icons.svg")
	try:
		with open(path) as f:
			return dict(re.findall(r'<symbol[^>]*id="icon-([a-z0-9-]+)"[^>]*>(.*?)</symbol>', f.read(), re.S))
	except OSError:
		return {}


def icon(name, size=20):
	"""An inline Lucide icon (Frappe ships the set), or nothing if Frappe lacks it."""
	paths = _lucide().get(name)
	if not paths:
		return ""
	return Markup(
		f'<svg class="hx-icon" xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
		'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" '
		f'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{" ".join(paths.split())}</svg>'
	)


# Guest forms ----------------------------------------------------------------------------------


def _clean(value, length=140):
	return strip_html(str(value or "")).strip()[:length]


# Albanian NIPT (NUIS): a letter, 8 digits and a check letter, e.g. L12345678A.
NIPT = re.compile(r"[A-Z]\d{8}[A-Z]")


def clean_nipt(value):
	return re.sub(r"[\s.-]", "", str(value or "")).upper()


def _check_email(email):
	email = _clean(email).lower()
	if not email or not validate_email_address(email):
		frappe.throw(_("Please enter a valid email address."), title=_("Email"))
	return email


def _staff():
	roles = frappe.get_all(
		"Has Role", filters={"parenttype": "User", "role": "HAT Staff"}, pluck="parent", distinct=True
	)
	return frappe.get_all("User", filters={"name": ("in", roles or [""]), "enabled": 1}, pluck="name")


def notify_staff(doc, subject):
	from hat.notifications import notify

	notify(_staff(), doc, subject)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=60 * 60)
def join(
	join_as: str,
	business_name: str,
	nipt: str,
	first_name: str,
	email: str,
	accept_terms: str | int | bool | None = None,
	last_name: str | None = None,
	job_title: str | None = None,
	phone: str | None = None,
	city: str | None = None,
	star_rating: str | None = None,
	hotel_type: str | None = None,
	number_of_rooms: str | int | None = None,
	client_sector: str | None = None,
	seats: str | int | None = None,
	supplies: str | None = None,
	delivery_regions: str | None = None,
	message: str | None = None,
	lang: str | None = None,
	website: str | None = None,
):
	"""The website's Join form. `website` is the honeypot: people never see it, bots fill it."""
	if website:
		return {"ok": True}
	if join_as == "Hotel":  # forms opened before clients replaced hotels (HAT-133)
		join_as = "Client"
	if join_as not in ("Client", "Distributor"):
		frappe.throw(_("Choose client or distributor."))
	if not _clean(business_name) or not _clean(first_name):
		frappe.throw(_("Please fill in the required fields."))
	nipt = clean_nipt(nipt)
	if not NIPT.fullmatch(nipt):
		frappe.throw(
			_("Please enter a valid NIPT: a letter, 8 digits and a letter, e.g. L12345678A."), title=_("NIPT")
		)
	if str(accept_terms).lower() not in ("1", "true", "on", "yes"):
		frappe.throw(_("Please accept the terms and the privacy policy."))
	hotel = join_as == "Client"
	sector, client_type = _client_choice(client_sector, hotel_type) if hotel else (None, None)
	doc = frappe.get_doc(
		{
			"doctype": "HAT Join Request",
			"join_as": join_as,
			"business_name": _clean(business_name),
			"nipt": nipt,
			"first_name": _clean(first_name),
			"last_name": _clean(last_name),
			"job_title": _clean(job_title),
			"email": _check_email(email),
			"phone": _clean(phone, 40),
			"city": _clean(city),
			"star_rating": _clean(star_rating, 1) if hotel and _clean(star_rating, 1) in "12345" else None,
			"client_sector": sector,
			"hotel_type": client_type,
			"number_of_rooms": frappe.utils.cint(number_of_rooms) if hotel else 0,
			"seats": frappe.utils.cint(seats) if hotel else 0,
			"supplies": _clean(supplies, 2000) if not hotel else None,
			"delivery_regions": _clean(delivery_regions, 2000) if not hotel else None,
			"message": _clean(message, 5000),
			"language": lang if lang in LANGUAGES else DEFAULT_LANGUAGE,
			"accepted_terms_on": now_datetime(),
		}
	)
	doc.insert(ignore_permissions=True)
	# The same answer whether or not the email already has an account: the form must not tell.
	return {"ok": True}


def _client_choice(sector, client_type):
	"""The sector and type a visitor chose, if they exist (a type outside the sector is dropped)."""
	sector = _clean(sector)
	client_type = _clean(client_type)
	if sector and not frappe.db.exists("HAT Client Sector", {"name": sector, "disabled": 0}):
		sector = None
	type_sector = client_type and frappe.db.get_value(
		"HAT Client Type", {"name": client_type, "disabled": 0}, "sector"
	)
	if not type_sector or (sector and type_sector != sector):
		return sector, None
	return type_sector, client_type


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=5, seconds=60 * 60)
def contact(
	full_name: str,
	email: str,
	message: str,
	subject: str | None = None,
	lang: str | None = None,
	website: str | None = None,
):
	"""The website's Contact form; `website` is the honeypot."""
	if website:
		return {"ok": True}
	if not _clean(full_name) or not _clean(message, 5000):
		frappe.throw(_("Please fill in the required fields."))
	frappe.get_doc(
		{
			"doctype": "HAT Contact Message",
			"full_name": _clean(full_name),
			"email": _check_email(email),
			"subject": _clean(subject) or _clean(message, 60),
			"message": _clean(message, 5000),
			"language": lang if lang in LANGUAGES else DEFAULT_LANGUAGE,
		}
	).insert(ignore_permissions=True)
	return {"ok": True}


def delete_old_messages():
	"""Daily: delete join requests that didn't lead to an account, and contact messages, after
	KEEP_DAYS. Approved requests stay: they record how the hotel or distributor joined."""
	cutoff = add_days(now_datetime(), -KEEP_DAYS)
	for doctype, filters in (
		("HAT Join Request", {"status": ("!=", "Approved"), "creation": ("<", cutoff)}),
		("HAT Contact Message", {"creation": ("<", cutoff)}),
	):
		for name in frappe.get_all(doctype, filters=filters, pluck="name"):
			frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
