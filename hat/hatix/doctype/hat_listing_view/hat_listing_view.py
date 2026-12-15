# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HATListingView(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		hotel: DF.Link | None
		listing: DF.Link
		user: DF.Link
		view_date: DF.Date
		views: DF.Int
	# end: auto-generated types

	pass
