# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, get_datetime, now_datetime

from hat.contracts import check_can_sell
from hat.hatix.doctype.hat_partnership.hat_partnership import (
	validate_party_group,
)
from hat.hatix.doctype.hat_quote_request.hat_quote_request import (
	get_request_distributors,
)
from hat.notifications import notify, users_of
from hat.verification import badge_name


class HATQuote(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from hat.hatix.doctype.hat_quote_item.hat_quote_item import HATQuoteItem

		client_sector: DF.Link | None
		client_type: DF.Link | None
		delivery_days: DF.Int
		distributor: DF.Link
		distributor_name: DF.Data | None
		hotel: DF.Link | None
		hotel_name: DF.Data | None
		items: DF.Table[HATQuoteItem]
		notes: DF.Text | None
		quote_deadline: DF.Datetime | None
		quote_request: DF.Link
		status: DF.Literal["Draft", "Submitted", "Awarded", "Not Awarded", "Withdrawn"]
		title: DF.Data | None
		total_amount: DF.Currency
		valid_until: DF.Date | None
	# end: auto-generated types

	_DOCTYPE_NAME = "HAT Quote"

	def validate(self):
		validate_party_group("Supplier", self.distributor, "Distributor")
		request = frappe.db.get_value(
			"HAT Quote Request",
			self.quote_request,
			["hotel", "status", "quote_deadline", "request_kind"],
			as_dict=True,
		)
		self.hotel = request.hotel
		self.request_kind = request.request_kind
		before = self.get_doc_before_save()
		if before and before.status in ("Awarded", "Not Awarded", "Withdrawn"):
			frappe.throw(_("A {0} quote cannot be changed").format(_(before.status)))
		self.validate_one_per_distributor()
		if self.status in ("Draft", "Submitted"):
			if request.status != "Open":
				frappe.throw(_("Quote request {0} is not open for quotes").format(self.quote_request))
			if get_datetime(request.quote_deadline) <= now_datetime():
				frappe.throw(_("The deadline for quote request {0} has passed").format(self.quote_request))
			if self.is_new() and self.distributor not in get_request_distributors(
				frappe.get_doc("HAT Quote Request", self.quote_request)
			):
				frappe.throw(
					_(
						"{0} does not receive this request: it was sent to other distributors, or {0} doesn't have the {1} badge"
					).format(frappe.bold(self.distributor_name or self.distributor), _(badge_name()))
				)
			self.sync_lines()
			self.sync_parts()
			if self.status == "Submitted":
				self.validate_has_price()
		self.calculate_totals()

	def sync_lines(self):
		"""A quote prices the request's lines: every line gets a row, and a distributor may add more
		rows to a line to offer other variants of it. Rows of lines no longer in the request go."""
		lines = get_quote_lines(self.quote_request, self.distributor)
		by_line = {line["request_item"]: line for line in lines}
		rows = {}
		for row in self.items:
			line = by_line.get(row.request_item)
			if not line:
				continue
			fields = {f: line[f] for f in ("item", "item_group", "description", "qty", "uom")}
			rows.setdefault(row.request_item, []).append(
				{
					**fields,
					"request_item": row.request_item,
					"listing": row.listing,
					"variant": row.variant,
					"can_supply": row.can_supply,
					"rate": row.rate,
					"remarks": row.remarks,
				}
			)
		self.set("items", [r for line in lines for r in rows.get(line["request_item"]) or [line]])
		self.validate_variants()

	def validate_variants(self):
		"""Each variant row is one of the distributor's published listings of the product, or
		a variant typed in. The rows of one product must tell the hotel which variant is which:
		at most one of them offers the product as requested, without naming a variant."""
		seen = {}
		for row in self.items:
			if row.listing:
				listing = frappe.db.get_value(
					"HAT Listing",
					row.listing,
					["title", "distributor", "item", "item_group", "published", "minimum_qty"],
					as_dict=True,
				)
				if not listing or listing.distributor != self.distributor or not listing.published:
					frappe.throw(
						_("Row {0}: {1} is not a published listing of {2}").format(
							row.idx,
							frappe.bold(row.listing),
							frappe.bold(self.distributor_name or self.distributor),
						)
					)
				# a line naming a product takes listings of that product; a category line, of that category
				matches = listing.item == row.item if row.item else listing.item_group == row.item_group
				if not matches:
					frappe.throw(
						_("Row {0}: listing {1} is not a {2}").format(
							row.idx, frappe.bold(listing.title), frappe.bold(row.description)
						)
					)
				if flt(listing.minimum_qty) > flt(row.qty):
					frappe.throw(
						_("Row {0}: the minimum order for {1} is {2}, the client asks for {3}").format(
							row.idx, frappe.bold(listing.title), listing.minimum_qty, row.qty
						)
					)
				row.variant = (row.variant or "").strip() or listing.title
			row.variant = (row.variant or "").strip()
			seen.setdefault(row.request_item, []).append(row)
		for rows in seen.values():
			if len(rows) < 2:
				continue
			keys = set()
			for row in rows:
				# one row may offer the product as requested; the others name their variant
				key = row.listing or row.variant.lower()
				if key in keys:
					frappe.throw(
						_("Row {0}: {1} is offered twice for {2}").format(
							row.idx, frappe.bold(row.variant), frappe.bold(row.description)
						)
						if key
						else _(
							"Row {0}: {1} has more than one offer; choose a listing or type the variant"
						).format(row.idx, frappe.bold(row.description))
					)
				keys.add(key)

	def sync_parts(self):
		"""A project quote prices the request's parts: one row per part, in the request's order."""
		if self.request_kind != "Project":
			self.set("parts", [])
			self.whole_project_price = 0
			self.only_whole = 0
			return
		existing = {row.request_part: row for row in self.parts if row.request_part}
		rows = []
		for part in frappe.get_all(
			"HAT Quote Request Part",
			filters={"parent": self.quote_request, "parenttype": "HAT Quote Request"},
			fields=["name", "title", "item_group", "description", "qty", "uom"],
			order_by="idx",
		):
			row = existing.get(part.name)
			rows.append(
				{
					"request_part": part.name,
					"title": part.title,
					"item_group": part.item_group,
					"description": part.description,
					"qty": part.qty,
					"uom": part.uom,
					"can_supply": row.can_supply if row else 1,
					"price": row.price if row else None,
					"included": row.included if row else None,
				}
			)
		self.set("parts", rows)
		if flt(self.whole_project_price) and not all(
			row.can_supply and flt(row.price) > 0 for row in self.parts
		):
			frappe.throw(
				_("To give a price for the whole project, price every part too, so the client can compare")
			)
		if self.only_whole and not flt(self.whole_project_price):
			frappe.throw(_("Enter the price for the whole project, or untick Only as a Whole"))

	def validate_has_price(self):
		if not any(row.can_supply and flt(row.rate) > 0 for row in self.items) and not any(
			row.can_supply and flt(row.price) > 0 for row in self.parts
		):
			frappe.throw(_("Enter a price for at least one product or part you can supply"))

	def validate_one_per_distributor(self):
		other = frappe.db.exists(
			"HAT Quote",
			{
				"quote_request": self.quote_request,
				"distributor": self.distributor,
				"status": ("!=", "Withdrawn"),
				"name": ("!=", self.name),
			},
		)
		if other and self.status != "Withdrawn":
			frappe.throw(
				_("{0} has already quoted on this request: {1}").format(self.distributor_name, other)
			)

	def calculate_totals(self):
		for row in self.items:
			if not row.can_supply:
				row.rate = 0
			row.amount = flt(row.qty) * flt(row.rate)
		for row in self.parts:
			if not row.can_supply:
				row.price = 0
		self.total_amount = sum(flt(row.amount) for row in self.items) + sum(
			flt(row.price) for row in self.parts
		)

	def on_update(self):
		update_quote_count(self.quote_request)

	def on_trash(self):
		update_quote_count(self.quote_request, exclude=self.name)

	@frappe.whitelist()
	def submit_quote(self) -> None:
		self.check_permission("write")
		if self.status != "Draft":
			frappe.throw(_("Only a Draft quote can be submitted"))
		check_can_sell(self.distributor)
		self.status = "Submitted"
		self.save()
		request = frappe.get_doc("HAT Quote Request", self.quote_request)
		notify(
			users_of("Customer", [request.hotel]),
			request,
			_("New quote from {0} for {1}").format(self.distributor_name, request.title),
		)

	@frappe.whitelist()
	def withdraw(self) -> None:
		self.check_permission("write")
		if self.status not in ("Draft", "Submitted"):
			frappe.throw(_("A {0} quote cannot be withdrawn").format(_(self.status)))
		self.status = "Withdrawn"
		self.save()


@frappe.whitelist()
def get_quote_lines(quote_request: str, distributor: str | None = None) -> list[dict]:
	"""The request's lines, priced from the distributor's marketplace listings where it has one."""
	from hat.hatix.doctype.hat_listing.hat_listing import (
		get_price_tiers,
		tier_price,
	)

	frappe.get_doc("HAT Quote Request", quote_request).check_permission("read")
	listings = {}
	if distributor:
		# the cheapest priced listing of each product starts the row; others are added as variants
		for listing in frappe.get_all(
			"HAT Listing",
			filters={
				"distributor": distributor,
				"published": 1,
				"price_type": ("in", ("Fixed Price", "Price on Quantity")),
			},
			fields=["name", "title", "item", "price", "price_type"],
			order_by="price asc",
		):
			listings.setdefault(listing.item, listing)

	def listed_price(listing, qty):
		if listing.price_type == "Price on Quantity":
			return tier_price(get_price_tiers(listing), qty) or listing.price
		return listing.price

	lines = []
	for row in frappe.get_all(
		"HAT Quote Request Item",
		filters={"parent": quote_request, "parenttype": "HAT Quote Request"},
		fields=["name", "item", "item_group", "description", "qty", "uom"],
		order_by="idx",
	):
		listing = listings.get(row.item) if row.item else None
		lines.append(
			{
				"request_item": row.name,
				"item": row.item,
				"item_group": row.item_group,
				"description": row.description,
				"qty": row.qty,
				"uom": row.uom,
				"listing": listing.name if listing else None,
				"variant": listing.title if listing else None,
				"can_supply": 1,
				"rate": listed_price(listing, row.qty) if listing else None,
			}
		)
	return lines


@frappe.whitelist()
def get_listing_offer(listing: str, qty: float) -> dict:
	"""A listing's title and its price for this quantity, to fill a variant row."""
	from hat.hatix.doctype.hat_listing.hat_listing import get_price_tiers, tier_price

	doc = frappe.get_doc("HAT Listing", listing)
	doc.check_permission("read")
	rate = None
	if doc.price_type == "Price on Quantity":
		rate = tier_price(get_price_tiers(doc), flt(qty)) or doc.price
	elif doc.price_type == "Fixed Price":
		rate = doc.price
	return {"title": doc.title, "rate": rate}


def update_quote_count(quote_request, exclude=None):
	filters = {"quote_request": quote_request, "status": ("in", ("Submitted", "Awarded", "Not Awarded"))}
	if exclude:
		filters["name"] = ("!=", exclude)
	# a counter, not an edit: keep the timestamp, or a hotel with the request open could no
	# longer award it ("modified after you have opened it")
	frappe.db.set_value(
		"HAT Quote Request",
		quote_request,
		"quote_count",
		frappe.db.count("HAT Quote", filters),
		update_modified=False,
	)
