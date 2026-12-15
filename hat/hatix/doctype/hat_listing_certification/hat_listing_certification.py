# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HATListingCertification(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		certificate_number: DF.Data | None
		certification: DF.Link
		document: DF.Attach | None
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		valid_until: DF.Date | None
		verified: DF.Check
	# end: auto-generated types

	pass
