# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

"""The text of distributor contracts, with placeholders filled in from each contract
(docs/specs/contracts.md). One default template per language."""

import frappe
from frappe import _
from frappe.model.document import Document


class HATContractTemplate(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		body: DF.TextEditor
		enabled: DF.Check
		is_default: DF.Check
		language: DF.Literal["sq", "en"]
		template_name: DF.Data
	# end: auto-generated types

	def validate(self):
		if self.is_default and not self.enabled:
			frappe.throw(_("A disabled template can't be the default."))
		self.check_body()

	def on_update(self):
		# One default per language
		if self.is_default:
			for other in frappe.get_all(
				"HAT Contract Template",
				filters={"language": self.language, "is_default": 1, "name": ("!=", self.name)},
				pluck="name",
			):
				frappe.db.set_value("HAT Contract Template", other, "is_default", 0)

	def check_body(self):
		"""Refuse a body that doesn't render, so the error shows here and not when sending."""
		from hat.contracts import sample_context

		try:
			frappe.render_template(self.body or "", sample_context(self.language))
		except Exception as e:
			frappe.throw(_("The contract text has an error in its placeholders: {0}").format(str(e)))


def default_template(language="sq"):
	return frappe.db.get_value(
		"HAT Contract Template", {"language": language, "is_default": 1, "enabled": 1}
	) or frappe.db.get_value(
		"HAT Contract Template", {"enabled": 1}, order_by="is_default desc, modified desc"
	)
