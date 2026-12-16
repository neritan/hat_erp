# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

"""A client or distributor asking to join Hatix from the website (/join).

HAT staff approve it, which creates the client (Customer) or distributor (Supplier) and its first
user, or reject it with a reason. Approval never marks a distributor verified: staff still check it.
"""

import frappe
from frappe import _
from frappe.model.document import Document

from hat.clients import check_client_details, sector_group
from hat.notifications import can_send_email
from hat.website import notify_staff


class HATJoinRequest(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		accepted_terms_on: DF.Datetime | None
		business_name: DF.Data
		city: DF.Data
		client_sector: DF.Link | None
		country: DF.Link | None
		customer: DF.Link | None
		delivery_regions: DF.SmallText | None
		email: DF.Data
		first_name: DF.Data
		hotel_type: DF.Link | None
		job_title: DF.Data | None
		join_as: DF.Literal["Client", "Distributor"]
		language: DF.Literal["sq", "en"]
		last_name: DF.Data | None
		message: DF.Text | None
		nipt: DF.Data
		number_of_rooms: DF.Int
		phone: DF.Data | None
		rejection_reason: DF.SmallText | None
		seats: DF.Int
		star_rating: DF.Literal["", "1", "2", "3", "4", "5"]
		status: DF.Literal["New", "Approved", "Rejected"]
		supplier: DF.Link | None
		supplies: DF.SmallText | None
		user: DF.Link | None
	# end: auto-generated types

	def validate(self):
		if self.join_as == "Client":
			check_client_details(
				self, "client_sector", "hotel_type", "star_rating", "number_of_rooms", "seats"
			)

	def after_insert(self):
		notify_staff(
			self,
			_("New request to join as {0}: {1}").format(
				_(self.join_as).lower(), frappe.bold(self.business_name)
			),
		)

	def _check_new(self):
		self.check_permission("write")
		if self.status != "New":
			frappe.throw(_("This request is already {0}.").format(_(self.status).lower()))

	@frappe.whitelist()
	def approve(self):
		"""Create the client or distributor and its first user; Frappe emails them a welcome link."""
		self._check_new()
		if frappe.db.exists("User", self.email):
			frappe.throw(
				_("{0} already has a user. Link that user to the client or distributor by hand.").format(
					frappe.bold(self.email)
				),
				title=_("User exists"),
			)
		hotel = self.join_as == "Client"
		party_doctype = "Customer" if hotel else "Supplier"
		for doctype in ("Customer", "Supplier"):
			if existing := frappe.db.get_value(doctype, {"tax_id": self.nipt}):
				frappe.throw(
					_("NIPT {0} already belongs to {1}.").format(
						frappe.bold(self.nipt), frappe.bold(existing)
					),
					title=_("Already registered"),
				)
		if frappe.db.exists(party_doctype, self.business_name):
			frappe.throw(
				_("A {0} named {1} already exists.").format(
					_(self.join_as).lower(), frappe.bold(self.business_name)
				),
				title=_("Already registered"),
			)

		if hotel:
			party = frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": self.business_name,
					"customer_group": sector_group(self.client_sector),
					"customer_type": "Company",
					"tax_id": self.nipt,
					"hat_city": self.city,
					"hat_client_sector": self.client_sector,
					"hat_star_rating": self.star_rating,
					"hat_hotel_type": self.hotel_type,
					"hat_number_of_rooms": self.number_of_rooms,
					"hat_seats": self.seats,
				}
			)
		else:
			party = frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": self.business_name,
					"supplier_group": "Distributor",
					"supplier_type": "Company",
					"tax_id": self.nipt,
					"country": self.country,
					"hat_verified": 0,
					"supplier_details": "\n".join(
						filter(
							None,
							[
								self.supplies,
								self.delivery_regions and _("Delivers to: {0}").format(self.delivery_regions),
							],
						)
					),
				}
			)
		party.insert(ignore_permissions=True)

		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": self.email,
				"first_name": self.first_name,
				"last_name": self.last_name,
				"mobile_no": self.phone,
				# Without an outgoing email account Frappe can't send it and logs an error instead
				"send_welcome_email": int(can_send_email()),
				# Clients have the Hotel role (internal id, docs/specs/clients.md)
				"roles": [{"role": "Hotel" if hotel else "Distributor"}],
				"hat_hotel" if hotel else "hat_distributor": party.name,
			}
		)
		user.flags.ignore_permissions = True
		user.insert()

		self.status = "Approved"
		self.set("customer" if hotel else "supplier", party.name)
		self.user = user.name
		self.save()

		if not user.send_welcome_email:
			frappe.msgprint(
				_(
					"No outgoing email account is set up, so the welcome email can't be sent. Send {0} a password reset link once email works."
				).format(frappe.bold(self.email)),
				title=_("Welcome email not sent"),
				indicator="orange",
			)
		return {"party": party.name, "user": user.name}

	@frappe.whitelist()
	def reject(self, reason: str):
		self._check_new()
		if not (reason or "").strip():
			frappe.throw(_("Give a reason."))
		self.status = "Rejected"
		self.rejection_reason = reason.strip()
		self.save()
