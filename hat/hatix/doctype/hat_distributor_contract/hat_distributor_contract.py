# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

"""A contract between Hatix and a distributor (docs/specs/contracts.md, hat/contracts.py).

HAT staff write it in Draft, then either send it for signature through DocuSign or mark it as
signed with the signed PDF uploaded. Everything but the internal notes is fixed once it leaves
Draft: a change of terms is a new contract.
"""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, add_years, date_diff, getdate, now_datetime, today

from hat import contracts, docusign
from hat.hatix.doctype.hat_contract_template.hat_contract_template import default_template
from hat.hatix.doctype.hat_listing.hat_listing import STAFF_ROLES

# Only these may change after Draft (the rest is the signed record)
EDITABLE_AFTER_DRAFT = ("internal_notes",)
FIXED_FIELDS = (
	"distributor",
	"template",
	"start_date",
	"end_date",
	"signing_method",
	"signer_name",
	"signer_email",
	"signed_pdf",
)


def check_staff():
	if not set(frappe.get_roles()) & STAFF_ROLES:
		frappe.throw(_("Only Hatix staff can do this."), frappe.PermissionError)


class HATDistributorContract(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from hat.hatix.doctype.hat_category_commission.hat_category_commission import (
			HATCategoryCommission,
		)
		from hat.hatix.doctype.hat_commission_reduction.hat_commission_reduction import (
			HATCommissionReduction,
		)

		commission_rates: DF.Table[HATCategoryCommission]
		commission_reductions: DF.Table[HATCommissionReduction]
		contract_pdf: DF.Attach | None
		contract_text: DF.TextEditor | None
		distributor: DF.Link
		distributor_name: DF.Data | None
		docusign_envelope_id: DF.Data | None
		docusign_status: DF.Data | None
		end_date: DF.Date
		internal_notes: DF.SmallText | None
		language: DF.Data | None
		renewed_by: DF.Link | None
		renewed_from: DF.Link | None
		sent_on: DF.Datetime | None
		signed_on: DF.Date | None
		signed_pdf: DF.Attach | None
		signer_email: DF.Data | None
		signer_name: DF.Data | None
		signing_method: DF.Literal["DocuSign", "Upload signed PDF"]
		start_date: DF.Date
		status: DF.Literal[
			"Draft", "Sent", "Signed", "Active", "Expired", "Terminated", "Declined", "Voided", "Cancelled"
		]
		status_reason: DF.SmallText | None
		template: DF.Link | None
		termination_date: DF.Date | None
		termination_reason: DF.SmallText | None
	# end: auto-generated types

	def before_insert(self):
		if not self.flags.hat_action:
			self.status = "Draft"
		if frappe.db.get_value("Supplier", self.distributor, "supplier_group") != "Distributor":
			frappe.throw(_("{0} is not a distributor").format(frappe.bold(self.distributor)))
		self.template = self.template or default_template()
		self.start_date = self.start_date or today()
		self.end_date = self.end_date or add_days(add_years(self.start_date, 1), -1)
		if not self.signer_email:
			self.set_signer()

	def set_signer(self):
		"""The distributor's primary contact signs, unless staff choose someone else."""
		contact = frappe.db.get_value("Supplier", self.distributor, "supplier_primary_contact")
		if contact:
			first, last, email = frappe.db.get_value(
				"Contact", contact, ["first_name", "last_name", "email_id"]
			)
			self.signer_name = self.signer_name or " ".join(filter(None, [first, last]))
			self.signer_email = email

	def validate(self):
		from hat.commission import validate_rates, validate_reductions

		if self.template:
			self.language = frappe.db.get_value("HAT Contract Template", self.template, "language")
		if self.start_date and self.end_date and getdate(self.end_date) < getdate(self.start_date):
			frappe.throw(_("The end date can't be before the start date."))
		validate_rates(self.commission_rates, _("Commission Rates"))
		validate_reductions(self, "commission_reductions")
		self.check_fixed()

	def on_update(self):
		# A status change made by Hatix counts for this save only
		self.flags.hat_action = False

	def on_trash(self):
		"""Only a Draft or Cancelled contract can be deleted: a signed one is the record. Deleting a
		renewal frees the contract it renewed (runs before Frappe's link check)."""
		if self.status not in ("Draft", "Cancelled"):
			frappe.throw(
				_("A {0} contract can't be deleted: it is the record of what was signed.").format(
					_(self.status)
				)
			)
		for name in frappe.get_all("HAT Distributor Contract", {"renewed_by": self.name}, pluck="name"):
			frappe.db.set_value("HAT Distributor Contract", name, "renewed_by", None, update_modified=False)

	def check_fixed(self):
		"""After Draft the contract is the signed record: only status changes made by Hatix itself
		and the internal notes."""
		before = self.get_doc_before_save()
		if self.is_new() or not before or before.status == "Draft" or self.flags.hat_action:
			return
		changed = [f for f in FIXED_FIELDS if str(self.get(f) or "") != str(before.get(f) or "")]
		for table, _supplier_field in contracts.TERM_TABLES:
			if contracts.term_rows(self.get(table)) != contracts.term_rows(before.get(table)):
				changed.append(table)
		if changed or self.status != before.status:
			frappe.throw(
				_(
					"A contract that has left Draft can't be changed. To change the terms, renew it or make a new contract."
				),
				title=_("Contract is fixed"),
			)

	def freeze(self):
		"""The text and PDF as they are signed."""
		self.contract_text = contracts.render_text(self)
		pdf = contracts.make_pdf(self, self.contract_text)
		self.contract_pdf = contracts.attach(self, f"{self.name}.pdf", pdf)
		return pdf

	def require_status(self, *statuses):
		if self.status not in statuses:
			frappe.throw(
				_("Not possible while the contract is {0}.").format(_(self.status)), title=_("Not allowed")
			)

	@frappe.whitelist()
	def send_for_signature(self):
		check_staff()
		self.require_status("Draft")
		if self.signing_method != "DocuSign":
			frappe.throw(_("This contract is signed outside Hatix: use Mark as Signed."))
		if not (self.signer_name and self.signer_email):
			frappe.throw(_("Enter the name and email of who signs for the distributor."))
		docusign.check_ready()
		contracts.check_overlap(self)
		self.save()
		pdf = self.freeze()
		self.docusign_envelope_id = docusign.send(self, pdf)
		self.docusign_status = "sent"
		self.sent_on = now_datetime()
		self.status = "Sent"
		self.flags.hat_action = True
		self.save()
		return self.status

	@frappe.whitelist()
	def mark_signed(self, signed_pdf: str, signed_on: str | None = None):
		check_staff()
		self.require_status("Draft")
		if not signed_pdf:
			frappe.throw(_("Upload the signed contract."))
		if signed_on and getdate(signed_on) > getdate(today()):
			frappe.throw(_("The signing date can't be in the future."))
		contracts.check_overlap(self)
		self.save()
		self.freeze()
		self.signed_pdf = signed_pdf
		self.signed_on = signed_on or today()
		self.flags.hat_action = True
		self.reattach(signed_pdf)
		contracts.signed(self)
		return self.status

	def reattach(self, file_url):
		"""An uploaded file belongs to this contract, private, so only who may read the contract
		gets it."""
		file = frappe.db.get_value("File", {"file_url": file_url}, ["name", "attached_to_name"], as_dict=True)
		if file and not file.attached_to_name:
			frappe.db.set_value(
				"File", file.name, {"attached_to_doctype": self.doctype, "attached_to_name": self.name}
			)

	@frappe.whitelist()
	def refresh_status(self):
		check_staff()
		self.require_status("Sent")
		return docusign.refresh(self)

	@frappe.whitelist()
	def void(self, reason: str):
		check_staff()
		self.require_status("Sent")
		if not reason:
			frappe.throw(_("Give a reason."))
		docusign.void(self, reason)
		self.status = "Voided"
		self.status_reason = reason
		self.docusign_status = "voided"
		self.flags.hat_action = True
		self.save()
		return self.status

	@frappe.whitelist()
	def back_to_draft(self):
		check_staff()
		self.require_status("Declined", "Voided")
		self.status = "Draft"
		for field in ("docusign_envelope_id", "docusign_status", "sent_on", "contract_pdf", "contract_text"):
			self.set(field, None)
		self.flags.hat_action = True
		self.save()
		return self.status

	@frappe.whitelist()
	def cancel_contract(self):
		check_staff()
		self.require_status("Draft")
		self.status = "Cancelled"
		self.flags.hat_action = True
		self.save()
		return self.status

	@frappe.whitelist()
	def terminate(self, termination_date: str, reason: str):
		"""End early: now, or on a later date (the daily job ends it then)."""
		check_staff()
		self.require_status("Signed", "Active")
		if not (termination_date and reason):
			frappe.throw(_("Give the termination date and reason."))
		date = getdate(termination_date)
		if date < getdate(self.start_date) and self.status == "Active":
			frappe.throw(_("The termination date can't be before the start date."))
		if date > getdate(self.end_date):
			frappe.throw(_("The termination date is after the end date: the contract ends anyway."))
		self.termination_date = date
		self.termination_reason = reason
		self.flags.hat_action = True
		if self.status == "Signed" and date < getdate(self.start_date):
			# Never started
			contracts.end(self, "Terminated")
			return self.status
		self.end_date = date
		if date <= getdate(today()):
			contracts.end(self, "Terminated")
		else:
			self.save()
		return self.status

	@frappe.whitelist()
	def renew(self):
		"""The next contract as a Draft: from the day after this one ends, as long, same terms."""
		check_staff()
		self.require_status("Signed", "Active", "Expired")
		if (
			self.renewed_by
			and frappe.db.get_value("HAT Distributor Contract", self.renewed_by, "status") != "Cancelled"
		):
			return self.renewed_by
		start = add_days(self.end_date, 1)
		if getdate(start) < getdate(today()):
			start = today()
		length = date_diff(self.end_date, self.start_date)
		# Without the signed documents, dates and history (no_copy fields)
		new = frappe.copy_doc(self, ignore_no_copy=False)
		new.update(
			{
				"status": "Draft",
				"start_date": start,
				"end_date": add_days(start, length),
				"renewed_from": self.name,
				"template": default_template(self.language or "sq") or self.template,
			}
		)
		new.insert()
		self.db_set("renewed_by", new.name)
		return new.name
