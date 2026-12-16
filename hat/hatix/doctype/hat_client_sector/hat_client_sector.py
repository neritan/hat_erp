# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HATClientSector(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		customer_group: DF.Link | None
		disabled: DF.Check
		has_seats: DF.Check
		has_stars_rooms: DF.Check
		sector_name: DF.Data
		sort_order: DF.Int
	# end: auto-generated types

	pass
