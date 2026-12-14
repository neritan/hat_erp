# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

"""A distributor applying for the Verified by HATix badge, or renewing it (docs/specs/verification.md).

The distributor uploads their documents and sends the request for review. HAT staff do the checks by
hand (NIPT, documents, site visit, fee) and tick them here; Approve then gives the badge for a year.
"""

import os

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime, today

from hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing import STAFF_ROLES
from hat.notifications import notify, users_of
from hat.verification import (
	OPEN_STATUSES,
	badge_name,
	can_renew,
	get_ratings,
	next_verified_until,
)
from hat.website import notify_staff

ALLOWED_EXTENSIONS = (".pdf", ".jpg", ".jpeg")
MAX_FILE_SIZE = 10 * 1024 * 1024
# Each check, with the fields that record who did it and when
CHECKS = {
	"nipt_checked": ("nipt_checked_by", "nipt_checked_on"),
	"documents_accepted": ("documents_accepted_by", "documents_accepted_on"),
	"site_visit_done": ("site_visit_by", "site_visit_on"),
	"fee_paid": (None, "fee_paid_on"),
}
# What a distributor may change, and in which statuses
DISTRIBUTOR_EDITABLE = ("Draft", "Rejected")


def is_staff():
	return bool(set(frappe.get_roles()) & STAFF_ROLES)


class HATixVerificationRequest(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from hat.hospitality_and_tourism_academy.doctype.hat_verification_document.hat_verification_document import (
			HATVerificationDocument,
		)

		distributor: DF.Link
		distributor_name: DF.Data | None
		documents: DF.Table[HATVerificationDocument]
		documents_accepted: DF.Check
		documents_accepted_by: DF.Link | None
		documents_accepted_on: DF.Date | None
		fee_paid: DF.Check
		fee_paid_on: DF.Date | None
		fee_reference: DF.Data | None
		nipt_checked: DF.Check
		nipt_checked_by: DF.Link | None
		nipt_checked_on: DF.Date | None
		ratings_html: DF.HTML | None
		rejection_reason: DF.SmallText | None
		request_type: DF.Literal["New", "Renewal"]
		reviewed_by: DF.Link | None
		reviewed_on: DF.Datetime | None
		revoke_reason: DF.SmallText | None
		site_visit_by: DF.Link | None
		site_visit_done: DF.Check
		site_visit_notes: DF.SmallText | None
		site_visit_on: DF.Date | None
		status: DF.Literal["Draft", "Pending Review", "Approved", "Rejected", "Expired", "Revoked"]
		submitted_on: DF.Datetime | None
		verified_until: DF.Date | None
	# end: auto-generated types

	def before_insert(self):
		if self.flags.hat_action:  # created by a patch or a test as it is
			return
		self.status = "Draft"
		if frappe.db.get_value("Supplier", self.distributor, "supplier_group") != "Distributor":
			frappe.throw(_("{0} is not a distributor").format(frappe.bold(self.distributor)))
		if open_request := frappe.db.get_value(
			"HATix Verification Request",
			{"distributor": self.distributor, "status": ("in", OPEN_STATUSES)},
		):
			frappe.throw(
				_("{0} already has an open request: {1}.").format(
					frappe.bold(self.distributor_name or self.distributor),
					frappe.get_desk_link("HATix Verification Request", open_request),
				),
				title=_("Request exists"),
			)
		verified, until, current = frappe.db.get_value(
			"Supplier", self.distributor, ["hat_verified", "hat_verified_until", "hat_verification_request"]
		)
		if verified and not can_renew(until):
			frappe.throw(
				_("{0} has the {1} badge until {2}. It can be renewed from 30 days before that date.").format(
					frappe.bold(self.distributor_name or self.distributor),
					_(badge_name()),
					frappe.format(until, "Date") if until else _("further notice"),
				),
				title=_("Already verified"),
			)
		earlier = current or frappe.db.get_value(
			"HATix Verification Request",
			{"distributor": self.distributor, "status": ("in", ("Approved", "Expired", "Revoked"))},
			order_by="creation desc",
		)
		self.request_type = "Renewal" if verified or earlier else "New"
		if self.request_type == "Renewal" and not self.documents and earlier:
			# Start from last year's documents; the distributor replaces the ones that changed
			for row in frappe.get_all(
				"HAT Verification Document",
				filters={"parenttype": self.doctype, "parent": earlier},
				fields=["document_type", "file", "note"],
				order_by="idx asc",
			):
				self.append("documents", row)

	def validate(self):
		before = self.get_doc_before_save()
		if not is_staff() and not self.flags.hat_action:
			self.check_distributor_edit(before)
		self.validate_documents(before)
		self.stamp_checks(before)

	def check_distributor_edit(self, before):
		if before and before.status not in DISTRIBUTOR_EDITABLE:
			frappe.throw(
				_("This request is {0}: it can't be changed.").format(_(before.status).lower()),
				title=_("Not allowed"),
			)
		if before and self.status != before.status:
			frappe.throw(_("Use Send for Review to send the request."), title=_("Not allowed"))

	def validate_documents(self, before):
		old = {row.name: row.file for row in before.documents} if before else {}
		for row in self.documents:
			if not row.file or old.get(row.name) == row.file:
				continue
			# With object storage the URL has no file name (hat/storage.py): read it from the File
			file = frappe.db.get_value(
				"File",
				{"file_url": row.file},
				["file_name", "file_size", "is_private"],
				as_dict=True,
				order_by="creation desc",
			) or frappe._dict(file_name=row.file.split("?")[0], is_private=row.file.startswith("/private/"))
			if os.path.splitext(file.file_name or "")[1].lower() not in ALLOWED_EXTENSIONS:
				frappe.throw(
					_("Row {0}: upload a PDF or JPG file.").format(row.idx), title=_("Wrong file type")
				)
			if (file.file_size or 0) > MAX_FILE_SIZE:
				frappe.throw(
					_("Row {0}: the file is larger than 10 MB.").format(row.idx), title=_("File too large")
				)
			if not file.is_private:
				frappe.throw(
					_("Row {0}: upload the file as private, so only you and Hatix staff can open it.").format(
						row.idx
					),
					title=_("Public file"),
				)

	def stamp_checks(self, before):
		"""Record who ticked each check and when; clear it when the check is unticked."""
		for check, (by, on) in CHECKS.items():
			ticked, was = self.get(check), before.get(check) if before else 0
			if ticked and not was:
				if by and not self.get(by):
					self.set(by, frappe.session.user)
				if on and not self.get(on):
					self.set(on, today())
			elif not ticked:
				for field in (by, on):
					if field:
						self.set(field, None)

	def run(self, status):
		"""Save a status change made by one of the actions below."""
		self.status = status
		self.flags.hat_action = True
		try:
			self.save()
		finally:
			self.flags.hat_action = False

	@frappe.whitelist()
	def send_for_review(self):
		self.check_permission("write")
		if self.status not in DISTRIBUTOR_EDITABLE:
			frappe.throw(_("This request is already {0}.").format(_(self.status).lower()))
		# No documents are required: HAT staff judge what was sent (decision of 2026-12-14)
		self.submitted_on = now_datetime()
		self.run("Pending Review")
		notify_staff(
			self,
			_("{0} asks for the {1} badge ({2})").format(
				frappe.bold(self.distributor_name or self.distributor),
				_(badge_name()),
				_(self.request_type).lower(),
			),
		)

	def _check_staff(self, *statuses):
		if not is_staff():
			frappe.throw(_("Only Hatix staff can do this."), frappe.PermissionError)
		self.check_permission("write")
		if self.status not in statuses:
			frappe.throw(_("This request is {0}.").format(_(self.status).lower()))

	@frappe.whitelist()
	def approve(self):
		self._check_staff("Pending Review")
		if missing := [self.meta.get_label(check) for check in CHECKS if not self.get(check)]:
			frappe.throw(
				_("Tick every check first. Not done yet: {0}.").format(", ".join(_(m) for m in missing)),
				title=_("Checks missing"),
			)
		current_until = frappe.db.get_value("Supplier", self.distributor, "hat_verified_until")
		self.verified_until = next_verified_until(
			current_until if frappe.db.get_value("Supplier", self.distributor, "hat_verified") else None
		)
		self.reviewed_by = frappe.session.user
		self.reviewed_on = now_datetime()
		self.rejection_reason = None
		self.run("Approved")
		frappe.db.set_value(
			"Supplier",
			self.distributor,
			{
				"hat_verified": 1,
				"hat_verified_until": self.verified_until,
				"hat_verification_request": self.name,
			},
		)
		self.notify_distributor(
			_("Your request for the {0} badge was approved. It is valid until {1}.").format(
				_(badge_name()), frappe.format(self.verified_until, "Date")
			)
		)

	@frappe.whitelist()
	def reject(self, reason: str):
		self._check_staff("Pending Review")
		if not (reason or "").strip():
			frappe.throw(_("Give a reason."))
		self.rejection_reason = reason.strip()
		self.reviewed_by = frappe.session.user
		self.reviewed_on = now_datetime()
		self.run("Rejected")
		self.add_comment(
			"Comment", _("Rejected: {0}").format(frappe.utils.escape_html(self.rejection_reason))
		)
		self.notify_distributor(
			_("Your request for the {0} badge was rejected: {1}").format(
				_(badge_name()), self.rejection_reason
			)
		)

	@frappe.whitelist()
	def revoke(self, reason: str):
		self._check_staff("Approved")
		if not (reason or "").strip():
			frappe.throw(_("Give a reason."))
		self.revoke_reason = reason.strip()
		self.reviewed_by = frappe.session.user
		self.reviewed_on = now_datetime()
		self.run("Revoked")
		if frappe.db.get_value("Supplier", self.distributor, "hat_verification_request") == self.name:
			frappe.db.set_value("Supplier", self.distributor, "hat_verified", 0)
		self.notify_distributor(
			_("Your {0} badge was revoked: {1}").format(_(badge_name()), self.revoke_reason)
		)

	@frappe.whitelist()
	def ratings(self) -> dict:
		"""The distributor's rating figures of the last 12 months, for the review."""
		if not is_staff():
			frappe.throw(_("Only Hatix staff can do this."), frappe.PermissionError)
		return get_ratings(self.distributor)

	def notify_distributor(self, subject):
		notify(users_of("Supplier", [self.distributor]), self, subject)
