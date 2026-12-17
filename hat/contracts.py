"""Distributor contracts (docs/specs/contracts.md).

Hatix signs a contract with every distributor (HAT Distributor Contract). A contract is written from
a template (HAT Contract Template), signed through DocuSign (hat/docusign.py) or outside Hatix with
the signed PDF uploaded, and runs from its start to its end date:

	Draft → Sent (DocuSign) → Signed → Active → Expired / Terminated

The active contract holds the commission terms: on activation they are copied to the distributor's
Commission tab, which hat/commission.py reads, and that tab turns read-only. With *Require an
Active Contract* on in Hatix Settings, a distributor sells only while it has an active contract:
`selling_condition`, `selling_filters`, `can_sell` and `check_can_sell` add that rule to the badge
everywhere selling is checked.
"""

import frappe
from frappe import _, _lt
from frappe.utils import add_days, cint, date_diff, flt, formatdate, getdate, nowdate, today

LIVE = ("Signed", "Active")
# What a distributor's users see: what was signed, never drafts or envelopes in flight
DISTRIBUTOR_STATUSES = ("Signed", "Active", "Expired", "Terminated")
REMINDER_DAYS = (30, 7)
SENT_REMINDER_DAYS = 14
TERM_TABLES = (
	("commission_rates", "hat_commission_rates"),
	("commission_reductions", "hat_commission_reductions"),
)
DATE_FORMAT = "dd.mm.yyyy"

PLACEHOLDERS = (
	("contract_number", _lt("The contract's number, e.g. CTR-2026-00012")),
	("distributor", _lt("The distributor's name")),
	("nipt", _lt("The distributor's NIPT (tax ID)")),
	("address", _lt("The distributor's primary address")),
	("city", _lt("The distributor's city")),
	("start_date", _lt("Start date")),
	("end_date", _lt("End date")),
	("signer_name", _lt("Who signs for the distributor")),
	("commission_table", _lt("Table of the agreed commission rates by category")),
	("reductions_table", _lt("Table of the reductions by order amount")),
	("default_commission_rate", _lt("Hatix's default commission rate, e.g. 5%")),
	("hatix_company", _lt("Hatix's legal entity (Hatix Settings)")),
	("hatix_signer_name", _lt("Who signs for Hatix (Hatix Settings, DocuSign)")),
	("today", _lt("Today's date")),
	("signatures", _lt("Both parties' signature lines; without it they are added at the end")),
)


# Selling: the badge, and with the setting on an active contract


def required():
	return bool(cint(frappe.db.get_single_value("HAT Settings", "require_active_contract")))


def selling_filters():
	"""Supplier filters for distributors that may sell."""
	filters = {"hat_verified": 1}
	if required():
		filters["hat_contract_active"] = 1
	return filters


def selling_condition(field):
	"""SQL: the distributor in `field` may sell."""
	contract = " and hat_contract_active = 1" if required() else ""
	return f"{field} in (select name from `tabSupplier` where hat_verified = 1{contract})"


def can_sell(distributor):
	values = frappe.db.get_value(
		"Supplier", distributor, ["hat_verified", "hat_contract_active"], as_dict=True
	)
	return bool(values and values.hat_verified and (values.hat_contract_active or not required()))


def check_can_sell(distributor):
	"""Refuse an order or request to a distributor without an active contract (when required). A
	distributor without the badge is refused where the badge is checked, as before."""
	if not required() or not frappe.db.get_value("Supplier", distributor, "hat_verified"):
		return
	if not frappe.db.get_value("Supplier", distributor, "hat_contract_active"):
		frappe.throw(
			_("{0} can't take orders or requests right now: it has no active contract with Hatix.").format(
				frappe.bold(frappe.db.get_value("Supplier", distributor, "supplier_name") or distributor)
			),
			title=_("Distributor not available"),
		)


# The contract's text


@frappe.whitelist()
def get_placeholders() -> list:
	frappe.has_permission("HAT Contract Template", "read", throw=True)
	return [(name, str(description)) for name, description in PLACEHOLDERS]


def money(value, lang):
	return frappe.format_value(flt(value), {"fieldtype": "Currency", "options": "currency"}, currency="ALL")


def commission_table(rows, lang):
	if not rows:
		return "<p>{}</p>".format(_("No agreed rates: Hatix's rates by category apply.", lang=lang))
	body = "".join(
		f"<tr><td>{frappe.utils.escape_html(r.item_group)}</td><td style='text-align:right'>{flt(r.commission_rate):g}%</td></tr>"
		for r in rows
	)
	category, rate = _("Category", lang=lang), _("Commission Rate", lang=lang)
	return (
		"<table class='hat-contract-table'><thead><tr>"
		f"<th>{category}</th><th style='text-align:right'>{rate}</th>"
		f"</tr></thead><tbody>{body}</tbody></table>"
	)


def reductions_table(rows, lang):
	if not rows:
		return "<p>{}</p>".format(
			_("No agreed reductions: Hatix's reductions by order amount apply.", lang=lang)
		)
	body = "".join(
		f"<tr><td>{money(r.from_amount, lang)}</td><td style='text-align:right'>{flt(r.coefficient):g}</td></tr>"
		for r in rows
	)
	amount, coefficient = _("Order total from", lang=lang), _("Coefficient", lang=lang)
	return (
		"<table class='hat-contract-table'><thead><tr>"
		f"<th>{amount}</th><th style='text-align:right'>{coefficient}</th>"
		f"</tr></thead><tbody>{body}</tbody></table>"
	)


def settings_value(field):
	return frappe.db.get_single_value("HAT Settings", field)


def contract_context(doc):
	lang = doc.language or "sq"
	supplier = (
		frappe.db.get_value(
			"Supplier", doc.distributor, ["supplier_name", "tax_id", "supplier_primary_address"], as_dict=True
		)
		or frappe._dict()
	)
	address = (
		frappe.db.get_value(
			"Address",
			supplier.supplier_primary_address,
			["address_line1", "address_line2", "city"],
			as_dict=True,
		)
		if supplier.supplier_primary_address
		else None
	)
	return {
		"contract_number": doc.name,
		"distributor": supplier.supplier_name or doc.distributor,
		"nipt": supplier.tax_id or "",
		"address": ", ".join(filter(None, [address.address_line1, address.address_line2])) if address else "",
		"city": (address.city if address else "") or "",
		"start_date": formatdate(doc.start_date, DATE_FORMAT) if doc.start_date else "",
		"end_date": formatdate(doc.end_date, DATE_FORMAT) if doc.end_date else "",
		"signer_name": doc.signer_name or "",
		"commission_table": commission_table(doc.commission_rates, lang),
		"reductions_table": reductions_table(doc.commission_reductions, lang),
		"default_commission_rate": f"{flt(settings_value('default_commission_rate')):g}%",
		"hatix_company": settings_value("legal_entity") or "Hatix",
		"hatix_signer_name": settings_value("docusign_hatix_signer_name") or "",
		"today": formatdate(today(), DATE_FORMAT),
	}


def sample_context(lang="sq"):
	"""Example values, to check a template renders."""
	doc = frappe._dict(
		name="CTR-2026-00001",
		language=lang,
		distributor="",
		start_date=today(),
		end_date=add_days(today(), 365),
		signer_name="",
		commission_rates=[],
		commission_reductions=[],
	)
	context = contract_context(doc)
	context["distributor"] = "Distributor Sh.p.k."
	context["signatures"] = ""
	return context


def signature_block(doc, lang):
	"""Both parties' signature lines, with the anchors DocuSign places its fields on (in white)."""
	context = contract_context(doc)
	signature, date = _("Signature", lang=lang), _("Date", lang=lang)

	def party(title, name, who):
		return (
			"<td style='width:50%;vertical-align:top;padding-top:24px'>"
			f"<p><b>{title}</b><br>{frappe.utils.escape_html(name)}</p>"
			f"<p style='margin-top:36px'>{signature}: "
			f"<span style='color:#ffffff'>/sig_{who}/</span> ____________________</p>"
			f"<p>{date}: <span style='color:#ffffff'>/date_{who}/</span> ____________</p></td>"
		)

	return (
		"<table style='width:100%;margin-top:32px'><tr>"
		+ party(
			_("For the Supplier", lang=lang),
			context["signer_name"] or context["distributor"],
			"distributor",
		)
		+ party(
			_("For the Operator", lang=lang),
			context["hatix_signer_name"] or context["hatix_company"],
			"hatix",
		)
		+ "</tr></table>"
	)


def render_text(doc):
	"""The template filled in from the contract, with the signature block."""
	if not doc.template:
		frappe.throw(_("Choose a contract template first."))
	body = frappe.db.get_value("HAT Contract Template", doc.template, "body") or ""
	lang = doc.language or frappe.db.get_value("HAT Contract Template", doc.template, "language") or "sq"
	signatures = signature_block(doc, lang)
	text = frappe.render_template(body, {**contract_context(doc), "signatures": signatures})
	# Where the template puts {{ signatures }}, else at the end
	return text if "/sig_distributor/" in text else text + signatures


PDF_STYLE = """
<style>
body { font-family: "Helvetica", "Arial", sans-serif; font-size: 11pt; line-height: 1.45; color: #111; }
h1, h2, h3 { margin: 18px 0 8px; }
.hat-contract-table { width: 100%; border-collapse: collapse; margin: 8px 0 12px; }
.hat-contract-table th, .hat-contract-table td { border: 1px solid #999; padding: 4px 8px; }
.hat-contract-table th { background: #f0f0f0; text-align: left; }
</style>
"""


def make_pdf(doc, text=None):
	from frappe.utils.pdf import get_pdf

	html = text or doc.contract_text or render_text(doc)
	return get_pdf(f"<html><head><meta charset='utf-8'>{PDF_STYLE}</head><body>{html}</body></html>")


def attach(doc, filename, content):
	"""A private file attached to the contract; returns its URL."""
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": filename,
			"content": content,
			"is_private": 1,
			"attached_to_doctype": doc.doctype,
			"attached_to_name": doc.name,
		}
	).insert(ignore_permissions=True)
	return file.file_url


@frappe.whitelist(methods=["GET"])
def preview_pdf(name: str):
	"""Download the contract as it would be sent (Draft) or as it was frozen."""
	doc = frappe.get_doc("HAT Distributor Contract", name)
	doc.check_permission("read")
	frappe.local.response.filename = f"{name}.pdf"
	frappe.local.response.filecontent = make_pdf(doc)
	frappe.local.response.type = "pdf"


# Status changes


def signed(doc):
	"""Signed by every party: Active from the start date, Signed until then."""
	doc.signed_on = doc.signed_on or today()
	doc.flags.hat_action = True
	if getdate(doc.start_date) <= getdate(today()):
		activate(doc)
	else:
		doc.status = "Signed"
		doc.save(ignore_permissions=True)
		sync_supplier(doc.distributor)


def activate(doc):
	doc.status = "Active"
	doc.flags.hat_action = True
	doc.save(ignore_permissions=True)
	apply_terms(doc)
	sync_supplier(doc.distributor)


def apply_terms(doc):
	"""Copy the contract's commission terms to the distributor, where orders read them."""
	supplier = frappe.get_doc("Supplier", doc.distributor)
	for contract_field, supplier_field in TERM_TABLES:
		supplier.set(supplier_field, [])
		for row in doc.get(contract_field):
			fields = (
				("item_group", "commission_rate")
				if contract_field == "commission_rates"
				else ("from_amount", "coefficient")
			)
			supplier.append(supplier_field, {f: row.get(f) for f in fields})
	supplier.hat_contract = doc.name
	supplier.flags.hat_contract = True
	supplier.flags.ignore_mandatory = True
	supplier.save(ignore_permissions=True)


def end(doc, status):
	"""Expired or Terminated: the distributor sells on only if another contract is active."""
	doc.status = status
	doc.flags.hat_action = True
	doc.save(ignore_permissions=True)
	sync_supplier(doc.distributor)
	if required() and not frappe.db.get_value("Supplier", doc.distributor, "hat_contract_active"):
		notify_staff_about(
			doc,
			_(
				"The contract with {0} has ended: it no longer sells on Hatix until a new contract is active."
			).format(frappe.bold(doc.distributor_name or doc.distributor)),
		)


def sync_supplier(distributor):
	"""The distributor's `hat_contract_active` follows its contracts."""
	active = frappe.db.exists("HAT Distributor Contract", {"distributor": distributor, "status": "Active"})
	if cint(frappe.db.get_value("Supplier", distributor, "hat_contract_active")) != int(bool(active)):
		frappe.db.set_value("Supplier", distributor, "hat_contract_active", int(bool(active)))


def overlapping(doc):
	"""Another Signed or Active contract of the distributor whose dates meet this one's."""
	return frappe.db.get_value(
		"HAT Distributor Contract",
		{
			"distributor": doc.distributor,
			"status": ("in", LIVE),
			"name": ("!=", doc.name),
			"start_date": ("<=", doc.end_date),
			"end_date": (">=", doc.start_date),
		},
	)


def check_overlap(doc):
	if other := overlapping(doc):
		frappe.throw(
			_(
				"{0} already has a signed contract for these dates: {1}. Change the dates, or terminate that contract first."
			).format(
				frappe.bold(doc.distributor_name or doc.distributor),
				frappe.get_desk_link("HAT Distributor Contract", other),
			),
			title=_("Contracts overlap"),
		)


# Distributors may read the commission terms, never change them once a contract has set them


def validate_supplier(doc, method=None):
	"""Supplier validate: after a contract, the Commission tab changes only through a contract."""
	if doc.is_new() or doc.flags.hat_contract or not doc.get("hat_contract"):
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	for _contract_field, supplier_field in TERM_TABLES:
		if term_rows(doc.get(supplier_field)) != term_rows(before.get(supplier_field)):
			frappe.throw(
				_(
					"These commission terms come from contract {0}. To change them, make a new contract."
				).format(frappe.get_desk_link("HAT Distributor Contract", doc.hat_contract)),
				title=_("Terms from a contract"),
			)


def term_rows(rows):
	return [
		(
			r.get("item_group"),
			flt(r.get("commission_rate")),
			flt(r.get("from_amount")),
			flt(r.get("coefficient")),
		)
		for r in rows or []
	]


# Permissions: a distributor's users read their own signed contracts


def is_distributor_only(user):
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import is_distributor_only as check

	return check(user)


def get_permission_query_conditions(user=None):
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import get_user_distributors

	user = user or frappe.session.user
	if not is_distributor_only(user):
		return ""
	mine = get_user_distributors(user) or [""]
	return "`tabHAT Distributor Contract`.distributor in ({}) and `tabHAT Distributor Contract`.status in ({})".format(
		", ".join(frappe.db.escape(d) for d in mine),
		", ".join(frappe.db.escape(s) for s in DISTRIBUTOR_STATUSES),
	)


def has_permission(doc, ptype=None, user=None):
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import get_user_distributors

	user = user or frappe.session.user
	if not is_distributor_only(user):
		return True
	return doc.distributor in get_user_distributors(user) and doc.status in DISTRIBUTOR_STATUSES


# The distributor form and profile


def get_supplier_dashboard(data):
	"""Supplier connections: the distributor's contracts."""
	data = frappe._dict(data or {})
	data.setdefault("non_standard_fieldnames", {})["HAT Distributor Contract"] = "distributor"
	data.setdefault("transactions", []).append({"label": _("Hatix"), "items": ["HAT Distributor Contract"]})
	return data


def contract_summary(distributor):
	"""The contract line of the distributor's profile, for HAT staff: the active contract, else the
	one on its way (Signed, Sent, Draft)."""
	order = ("Active", "Signed", "Sent", "Draft")
	contracts_ = frappe.get_all(
		"HAT Distributor Contract",
		filters={"distributor": distributor, "status": ("in", order)},
		fields=["name", "status", "end_date"],
		order_by="start_date desc",
	)
	contracts_.sort(key=lambda c: order.index(c.status))
	return {"required": required(), **(contracts_[0] if contracts_ else {})}


# The distributor's dashboard


def get_status(distributor):
	"""The contract line of the distributor's dashboard banner."""
	contract = frappe.db.get_value(
		"HAT Distributor Contract",
		{"distributor": distributor, "status": "Active"},
		["name", "end_date", "signed_pdf"],
		as_dict=True,
	)
	upcoming = frappe.db.get_value(
		"HAT Distributor Contract",
		{"distributor": distributor, "status": "Signed"},
		["name", "start_date"],
		as_dict=True,
		order_by="start_date asc",
	)
	return {
		"required": required(),
		"active": contract,
		"upcoming": upcoming,
		"ends_soon": bool(contract and date_diff(contract.end_date, today()) <= REMINDER_DAYS[0]),
	}


# Scheduled jobs


def notify_staff_about(doc, subject):
	from hat.website import notify_staff

	notify_staff(doc, subject)


def daily():
	"""Expire and start contracts, and remind HAT staff before contracts end or while one waits for
	signatures."""
	for name in frappe.get_all(
		"HAT Distributor Contract",
		filters={"status": ("in", LIVE), "end_date": ("<", today())},
		pluck="name",
	):
		doc = frappe.get_doc("HAT Distributor Contract", name)
		end(doc, "Terminated" if doc.termination_date else "Expired")

	for name in frappe.get_all(
		"HAT Distributor Contract",
		filters={"status": "Signed", "start_date": ("<=", today())},
		pluck="name",
	):
		activate(frappe.get_doc("HAT Distributor Contract", name))

	for days in REMINDER_DAYS:
		for doc in frappe.get_all(
			"HAT Distributor Contract",
			filters={
				"status": "Active",
				"end_date": add_days(today(), days),
				"termination_date": ("is", "not set"),
			},
			fields=["name", "distributor", "distributor_name", "end_date"],
		):
			if frappe.db.exists(
				"HAT Distributor Contract",
				{"distributor": doc.distributor, "status": "Signed", "start_date": (">", doc.end_date)},
			):
				continue
			notify_staff_about(
				frappe.get_doc("HAT Distributor Contract", doc.name),
				_("The contract with {0} ends on {1}. Renew it.").format(
					frappe.bold(doc.distributor_name or doc.distributor), formatdate(doc.end_date)
				),
			)

	waiting_since = add_days(nowdate(), -SENT_REMINDER_DAYS)
	for doc in frappe.get_all(
		"HAT Distributor Contract",
		filters={
			"status": "Sent",
			"sent_on": ("between", (f"{waiting_since} 00:00:00", f"{waiting_since} 23:59:59")),
		},
		fields=["name", "distributor", "distributor_name"],
	):
		notify_staff_about(
			frappe.get_doc("HAT Distributor Contract", doc.name),
			_("The contract with {0} was sent for signature {1} days ago and is not signed yet.").format(
				frappe.bold(doc.distributor_name or doc.distributor), SENT_REMINDER_DAYS
			),
		)


def hourly():
	"""Ask DocuSign about every contract waiting for signatures (webhooks can be missed, and can't
	reach a site that isn't public)."""
	from hat import docusign

	if not docusign.enabled():
		return
	for name in frappe.get_all(
		"HAT Distributor Contract",
		filters={"status": "Sent", "docusign_envelope_id": ("is", "set")},
		pluck="name",
	):
		frappe.db.savepoint("hat_docusign_refresh")
		try:
			docusign.refresh(frappe.get_doc("HAT Distributor Contract", name))
		except Exception:
			# One envelope's error doesn't stop the others
			frappe.db.rollback(save_point="hat_docusign_refresh")
			frappe.log_error(title=f"DocuSign status of {name}")
