# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document


class HATOrderRequestItem(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		amount: DF.Currency
		description: DF.SmallText
		item: DF.Link | None
		item_group: DF.Link
		listing: DF.Link | None
		listing_discount: DF.Percent
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		qty: DF.Float
		rate: DF.Currency
		receipt_note: DF.SmallText | None
		received_qty: DF.Float
		uom: DF.Link | None
	# end: auto-generated types

	_DOCTYPE_NAME = "HAT Order Request Item"
