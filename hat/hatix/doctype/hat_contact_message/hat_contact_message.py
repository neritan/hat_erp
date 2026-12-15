# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

"""A message sent from the website's contact page (/contact). Staff reply by email from it."""

import frappe
from frappe import _
from frappe.model.document import Document

from hat.website import notify_staff


class HATContactMessage(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		email: DF.Data
		full_name: DF.Data
		language: DF.Literal["sq", "en"]
		message: DF.Text
		status: DF.Literal["New", "Replied", "Closed"]
		subject: DF.Data | None
	# end: auto-generated types

	def after_insert(self):
		notify_staff(
			self, _("New message from {0}: {1}").format(frappe.bold(self.full_name), self.subject or "")
		)
