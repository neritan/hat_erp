# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HATCertification(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		certification_name: DF.Data
		description: DF.SmallText | None
		disabled: DF.Check
		issuer: DF.Data | None
		logo: DF.AttachImage | None
		website: DF.Data | None
	# end: auto-generated types

	pass
