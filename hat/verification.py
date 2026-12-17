"""Verified by HATix: the badge a distributor needs to publish listings and to be seen by hotels.

Distributors apply with a HATix Verification Request; HAT staff approve it against a checklist, which
sets the badge on the Supplier (`hat_verified`) with an end date (`hat_verified_until`). A daily job
reminds distributors to renew and removes the badge once the date plus the grace days has passed.
The badge's name is set in Hatix Settings. See docs/specs/verification.md.
"""

import frappe
from frappe import _
from frappe.utils import add_days, add_years, getdate, today

DEFAULT_BADGE = "Verified by HATix"
DEFAULT_GRACE_DAYS = 30
REMINDER_DAYS = (30, 7)
RENEW_FROM_DAYS = 30
OPEN_STATUSES = ("Draft", "Pending Review", "Rejected")


def badge_name():
	"""The badge's name from Hatix Settings, untranslated (callers pass it through _())."""
	return frappe.db.get_single_value("HAT Settings", "verification_badge_name") or DEFAULT_BADGE


def grace_days():
	value = frappe.db.get_single_value("HAT Settings", "verification_grace_days")
	return DEFAULT_GRACE_DAYS if value is None else max(int(value), 0)


def boot(bootinfo):
	bootinfo["hat_verification"] = {"badge": badge_name()}


def on_settings_update(settings):
	"""HAT Settings on_update: the Supplier's badge field carries the badge's name as its label."""
	label = settings.verification_badge_name or DEFAULT_BADGE
	field = frappe.db.get_value(
		"Custom Field", {"dt": "Supplier", "fieldname": "hat_verified"}, ["name", "label"]
	)
	if field and field[1] != label:
		frappe.db.set_value("Custom Field", field[0], "label", label)
		frappe.clear_cache(doctype="Supplier")


def validate_supplier(doc, method=None):
	"""Supplier validate: only an approved HATix Verification Request gives the badge. Taking it away by
	hand stays possible for emergencies; Revoke on the request is the normal way."""
	if doc.is_new() or doc.flags.hat_verification:
		return
	if doc.hat_verified and not frappe.db.get_value("Supplier", doc.name, "hat_verified"):
		frappe.throw(
			_(
				"Only an approved verification request gives the {0} badge. Approve the distributor's request instead."
			).format(frappe.bold(_(badge_name()))),
			title=_("Not allowed"),
		)


def can_renew(verified_until, on=None):
	"""A verified distributor can renew from RENEW_FROM_DAYS before the end date; with no end date the
	badge doesn't expire, so there is nothing to renew."""
	if not verified_until:
		return False
	return getdate(on or today()) >= getdate(add_days(verified_until, -RENEW_FROM_DAYS))


def next_verified_until(current_until, approved_on=None):
	"""A year from approval, or a year after the current date for a renewal approved before it ran out,
	so the distributor loses no days."""
	start = getdate(approved_on or today())
	if current_until and getdate(current_until) >= start:
		start = getdate(current_until)
	return add_years(start, 1)


@frappe.whitelist()
def get_statuses() -> list:
	"""The dashboard: one status per distributor the user represents (their User Permissions)."""
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import (
		get_user_distributors,
	)

	statuses = [get_status(d) for d in get_user_distributors(frappe.session.user)]
	return sorted(filter(None, statuses), key=lambda s: s["distributor_name"] or s["distributor"])


@frappe.whitelist()
def get_status(distributor: str | None = None) -> dict | None:
	"""What the distributor's dashboard shows: the badge, its end date and the open request."""
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import (
		get_user_distributors,
	)

	mine = get_user_distributors(frappe.session.user)
	distributor = distributor or (mine[0] if len(mine) == 1 else None)
	if not distributor:
		return None
	if distributor not in mine:
		frappe.has_permission("Supplier", "read", distributor, throw=True)

	supplier = frappe.db.get_value(
		"Supplier",
		distributor,
		["name", "supplier_name", "supplier_group", "hat_verified", "hat_verified_until"],
		as_dict=True,
	)
	if not supplier or supplier.supplier_group != "Distributor":
		return None
	request = frappe.get_all(
		"HATix Verification Request",
		filters={"distributor": distributor, "status": ("in", OPEN_STATUSES)},
		fields=["name", "status", "request_type", "rejection_reason"],
		order_by="creation desc",
		limit=1,
	)
	return {
		"distributor": supplier.name,
		"distributor_name": supplier.supplier_name,
		"badge": badge_name(),
		"verified": bool(supplier.hat_verified),
		"verified_until": supplier.hat_verified_until,
		"in_grace": bool(
			supplier.hat_verified
			and supplier.hat_verified_until
			and getdate(supplier.hat_verified_until) < getdate(today())
		),
		"can_renew": bool(supplier.hat_verified) and can_renew(supplier.hat_verified_until),
		"request": request[0] if request else None,
		"can_apply": frappe.has_permission("HATix Verification Request", "create"),
		"contract": contract_status(supplier.name),
	}


def contract_status(distributor):
	from hat.contracts import get_status

	return get_status(distributor)


def get_ratings(distributor, since=None):
	"""Rating figures of the last 12 months, for the review of a renewal."""
	since = since or add_years(today(), -1)
	rows = frappe.get_all(
		"HAT Distributor Rating",
		filters={"distributor": distributor, "creation": (">=", since)},
		fields=["rating", "delivery"],
	)

	def average(field):
		values = [r[field] for r in rows if r[field]]
		return round(sum(values) / len(values) * 5, 1) if values else None

	return {"count": len(rows), "rating": average("rating"), "delivery": average("delivery")}


def expire_verifications():
	"""Daily: remind distributors before their badge ends, and remove it once the end date plus the
	grace days (Hatix Settings) has passed."""
	from hat.notifications import notify, users_of
	from hat.website import notify_staff

	badge = _(badge_name())
	for days in REMINDER_DAYS:
		for supplier in frappe.get_all(
			"Supplier",
			filters={"hat_verified": 1, "hat_verified_until": add_days(today(), days)},
			fields=["name", "hat_verification_request"],
		):
			request = current_request(supplier)
			if request:
				notify(
					users_of("Supplier", [supplier.name]),
					request,
					_("Your {0} badge ends in {1} days. Renew it from your dashboard.").format(badge, days),
				)

	last_valid_day = add_days(today(), -(grace_days() + 1))
	for supplier in frappe.get_all(
		"Supplier",
		filters={"hat_verified": 1, "hat_verified_until": ("<=", last_valid_day)},
		fields=["name", "supplier_name", "hat_verification_request"],
	):
		frappe.db.set_value("Supplier", supplier.name, "hat_verified", 0)
		request = current_request(supplier)
		if not request:
			continue
		if request.status == "Approved":
			request.db_set("status", "Expired")
		notify(
			users_of("Supplier", [supplier.name]),
			request,
			_("Your {0} badge has expired. Your listings are hidden from clients until you renew it.").format(
				badge
			),
		)
		notify_staff(
			request,
			_("The {0} badge of {1} has expired.").format(
				badge, frappe.bold(supplier.supplier_name or supplier.name)
			),
		)


def current_request(supplier):
	if supplier.hat_verification_request and frappe.db.exists(
		"HATix Verification Request", supplier.hat_verification_request
	):
		return frappe.get_doc("HATix Verification Request", supplier.hat_verification_request)
	return None


@frappe.whitelist(methods=["POST"])
def start_request(distributor: str) -> str:
	"""Apply or Renew on the dashboard: a draft request, with last year's documents for a renewal."""
	request = frappe.get_doc({"doctype": "HATix Verification Request", "distributor": distributor})
	request.insert()
	return request.name


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def distributor_query(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | None = None
) -> list:
	"""Link search for the Distributor of a verification request: a distributor user gets their own,
	HAT staff every distributor. Frappe's own search filters Supplier on `disabled`, a back-office
	field distributors may not read (hat/install.py BACK_OFFICE_TABS), so it fails for them."""
	from hat.hatix.doctype.hat_listing.hat_listing import STAFF_ROLES
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import (
		get_user_distributors,
	)

	conditions = {"supplier_group": "Distributor"}
	if set(frappe.get_roles()) & STAFF_ROLES:
		conditions["disabled"] = 0
	else:
		# Their own, even if disabled in the back office: they can't see that flag, and it is
		# for Hatix staff to decide on the request
		conditions["name"] = ("in", get_user_distributors(frappe.session.user) or [""])
	txt = f"%{txt or ''}%"
	return frappe.get_all(
		"Supplier",
		filters=conditions,
		or_filters=[["name", "like", txt], ["supplier_name", "like", txt]],
		fields=["name", "supplier_name"],
		order_by="supplier_name asc",
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)
