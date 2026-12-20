# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cstr, flt, getdate, today

from hat.clients import check_serves, validate_client
from hat.commission import clear_line_commissions, set_line_commissions
from hat.contracts import check_can_sell
from hat.hatix.doctype.hat_partnership.hat_partnership import (
	get_active_partnership,
	validate_party_group,
)
from hat.notifications import order_status_changed

# What people choose on an order; the rest (amounts, commission, what was received) is worked out
ORDER_INPUTS = (
	"request_type",
	"hotel",
	"distributor",
	"transaction_date",
	"required_by",
	"delivery_address",
	"notes",
	"quote_request",
	"quote",
)
LINE_INPUTS = ("listing", "item_group", "item", "description", "qty", "uom", "rate")


class HATOrderRequest(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from hat.hatix.doctype.hat_order_request_item.hat_order_request_item import (
			HATOrderRequestItem,
		)

		client_sector: DF.Link | None
		client_type: DF.Link | None
		commission_amount: DF.Currency
		commission_type: DF.Data | None
		delivered_in_part: DF.Check
		delivery_address: DF.Link | None
		distributor: DF.Link
		distributor_name: DF.Data | None
		hotel: DF.Link
		hotel_name: DF.Data | None
		items: DF.Table[HATOrderRequestItem]
		notes: DF.Text | None
		ordered_total: DF.Currency
		partnership: DF.Link | None
		quote: DF.Link | None
		quote_request: DF.Link | None
		request_type: DF.Literal["Request for Quotation", "Order"]
		required_by: DF.Date | None
		status: DF.Literal[
			"Draft", "Sent", "Quoted", "Accepted", "Delivered", "Completed", "Rejected", "Cancelled"
		]
		total_amount: DF.Currency
		transaction_date: DF.Date
	# end: auto-generated types

	_DOCTYPE_NAME = "HAT Order Request"

	def validate(self):
		self.check_edit_allowed()
		validate_client(self.hotel)
		validate_party_group("Supplier", self.distributor, "Distributor")
		if self.status == "Draft" or (self.status == "Sent" and self.has_value_changed("status")):
			if not self.quote:  # a quote's distributor already received the client's request
				check_serves(self.distributor, self.hotel)
				check_can_sell(self.distributor)
			self.validate_listings()
		if self.status == "Completed" and self.has_value_changed("status"):
			self.set_received()
		self.calculate_totals()
		self.set_partnership_and_commission()
		if self.status in ("Quoted", "Accepted", "Delivered", "Completed"):
			self.validate_rates()
		if self.status == "Sent" and self.has_value_changed("status"):
			self.warn_unavailable_listings()
			warning = minimum_order_warning(self)
			if warning:
				frappe.msgprint(warning, indicator="orange", alert=True)
		if self.is_new() or self.has_value_changed("distributor") or self.has_value_changed("hotel"):
			self.warn_if_outside_coverage()

	def on_update(self):
		order_status_changed(self)

	def on_trash(self):
		if self.status != "Draft" and not self.flags.ignore_permissions and not is_staff():
			frappe.throw(
				_("Order {0} has been sent to the distributor: cancel it instead of deleting it").format(
					self.name
				),
				frappe.PermissionError,
			)

	def check_edit_allowed(self):
		"""Outside the workflow actions a saved order changes only as its state allows (HAT-136): the
		client its Draft, the distributor the prices on request of a Sent order, HAT staff anything
		(the order's history keeps their changes). A workflow action reloads the order before it
		changes the state, so it brings no other change with it."""
		if self.is_new() or self.flags.ignore_permissions or is_staff():
			return
		before = self.get_doc_before_save()
		if not before:
			return
		roles = set(frappe.get_roles())
		if before.status == "Draft" and "Hotel" in roles:
			return
		changed = self.changed_inputs(before)
		if before.status == "Sent" and "Distributor" in roles:
			changed = [
				(field, line)
				for field, line in changed
				if not (field == "rate" and self.priced_on_request(line))
			]
		if changed:
			frappe.throw(
				_("Order {0} is {1}: only its actions can change it now").format(self.name, _(before.status)),
				frappe.PermissionError,
			)

	def changed_inputs(self, before):
		"""(field, line) for every input that differs from the saved order; line is None for the order."""
		changed = [(field, None) for field in ORDER_INPUTS if same(self, field) != same(before, field)]
		saved = {line.name: line for line in before.items}
		if {line.name for line in self.items} != set(saved):
			changed.append(("items", None))
		for line in self.items:
			old = saved.get(line.name)
			if old:
				changed += [(field, line) for field in LINE_INPUTS if same(line, field) != same(old, field)]
		return changed

	def priced_on_request(self, line):
		"""A line the distributor prices: a listing priced on request, or a line without a listing.
		Prices awarded from a quote stand."""
		if self.quote:
			return False
		return not line.listing or (
			frappe.db.get_value("HAT Listing", line.listing, "price_type") == "Price on Request"
		)

	def validate_listings(self):
		"""Marketplace lines: listing must belong to the distributor and meet its minimum quantity.

		A request made only of listings is an Order, or a Request for Quotation if any is priced on request.
		Lines are re-priced from the listing while Draft and once more when sent: the quantity range,
		the partnership, and the listing's discount if it still runs and has units left."""
		from hat.hatix.doctype.hat_listing.hat_listing import (
			DISCOUNT_FIELDS,
			get_rate_details,
		)

		price_types, in_this_order, discount_ended = set(), {}, []
		for item in self.items:
			if not item.listing:
				continue
			listing = frappe.db.get_value(
				"HAT Listing",
				item.listing,
				[
					"name",
					"title",
					"distributor",
					"minimum_qty",
					"price_type",
					"price",
					"item_group",
					*DISCOUNT_FIELDS,
				],
				as_dict=True,
			)
			if self.quote:
				# awarded from a quote: the quoted price stands, and the quote checked the minimum
				if listing.distributor != self.distributor:
					frappe.throw(
						_("Row {0}: {1} is not a listing of {2}").format(
							item.idx,
							frappe.bold(listing.title),
							frappe.bold(self.distributor_name or self.distributor),
						)
					)
				continue
			if listing.price_type == "Price on Request":
				item.listing_discount = 0
			else:
				rate, discount = get_rate_details(
					listing,
					self.hotel,
					self.transaction_date,
					flt(item.qty),
					order=self.name,
					also_ordered=in_this_order.get(listing.name, 0),
					discount_on=today(),
				)
				if flt(item.listing_discount) and not discount:
					discount_ended.append(listing.title)
				item.rate, item.listing_discount = rate, discount
				if discount:
					in_this_order[listing.name] = in_this_order.get(listing.name, 0) + flt(item.qty)
			if listing.distributor != self.distributor:
				frappe.throw(
					_("Row {0}: {1} is not a listing of {2}").format(
						item.idx,
						frappe.bold(listing.title),
						frappe.bold(self.distributor_name or self.distributor),
					)
				)
			if flt(item.qty) < flt(listing.minimum_qty):
				frappe.throw(
					_("Row {0}: the minimum order for {1} is {2}").format(
						item.idx, frappe.bold(listing.title), listing.minimum_qty
					)
				)
			price_types.add(listing.price_type)
		if discount_ended:
			frappe.msgprint(
				_("The discount on {0} has ended or has too few units left, so the price is updated.").format(
					", ".join(frappe.bold(t) for t in discount_ended)
				),
				indicator="orange",
				alert=True,
			)
		if price_types and all(item.listing for item in self.items):
			self.request_type = "Request for Quotation" if "Price on Request" in price_types else "Order"

	def warn_unavailable_listings(self):
		unavailable = [
			item.description
			for item in self.items
			if item.listing
			and frappe.db.get_value("HAT Listing", item.listing, ["published", "availability"])
			!= (1, "Available")
		]
		if unavailable:
			frappe.msgprint(
				_("No longer available on the marketplace: {0}").format(", ".join(unavailable)),
				indicator="orange",
				alert=True,
			)

	def set_received(self):
		"""Confirming receipt: what arrived of each line (Delivered in Part, confirm_receipt), else
		all of it (Confirm Receipt).

		When something is missing the order is Delivered in Part, and its amounts, total and
		commission are on what was received."""
		received = frappe.flags.hat_received or {}
		for item in self.items:
			line = received.get(item.name) or {}
			qty = flt(line.get("received_qty", item.qty))
			if qty < 0 or qty > flt(item.qty):
				frappe.throw(
					_("Row {0}: the quantity received must be between 0 and the {1} ordered").format(
						item.idx, frappe.format(item.qty, {"fieldtype": "Float"})
					)
				)
			item.received_qty = qty
			item.receipt_note = (line.get("receipt_note") or "").strip() or None
		if not any(flt(item.received_qty) for item in self.items):
			frappe.throw(
				_(
					"Nothing was received. Don't confirm the order: write to the distributor, or contact Hatix."
				)
			)
		self.delivered_in_part = int(any(flt(i.received_qty) < flt(i.qty) for i in self.items))

	def calculate_totals(self):
		self.ordered_total = sum(flt(item.qty) * flt(item.rate) for item in self.items)
		for item in self.items:
			qty = item.received_qty if self.delivered_in_part else item.qty
			item.amount = flt(qty) * flt(item.rate)
		self.total_amount = sum(flt(item.amount) for item in self.items)

	def set_partnership_and_commission(self):
		partnership = get_active_partnership(self.distributor, self.hotel, self.transaction_date)
		self.partnership = partnership.name if partnership else None
		if not partnership:
			# Every registered party is a HAT partner: Hatix's rates per category apply
			self.commission_type = "HAT Default"
			set_line_commissions(self)
			return
		# The partnership's terms apply to the whole order (how they combine with the category
		# rates is still to be decided, docs/specs/commission.md)
		clear_line_commissions(self)
		self.commission_type = partnership.commission_type
		if self.commission_type == "None":
			self.commission_amount = 0
		elif self.commission_type == "Fixed Amount per Order":
			self.commission_amount = flt(partnership.commission_amount)
		else:
			self.commission_amount = flt(self.total_amount) * flt(partnership.commission_rate) / 100

	def validate_rates(self):
		missing = [str(item.idx) for item in self.items if not flt(item.rate)]
		if missing:
			frappe.throw(
				_("Enter a rate for item rows {0} before the request is quoted").format(", ".join(missing))
			)

	def warn_if_outside_coverage(self):
		territory = frappe.db.get_value("Customer", self.hotel, "territory")
		covered = frappe.get_all(
			"HAT Coverage Area",
			filters={"parent": self.distributor, "parenttype": "Supplier"},
			pluck="territory",
		)
		if covered and territory and territory not in covered:
			frappe.msgprint(
				_("{0} does not list {1} in its delivery coverage").format(
					frappe.bold(self.distributor_name or self.distributor), frappe.bold(territory)
				),
				indicator="orange",
				alert=True,
			)


def is_staff(user=None):
	from hat.hatix.doctype.hat_listing.hat_listing import STAFF_ROLES

	user = user or frappe.session.user
	return user == "Administrator" or bool(set(frappe.get_roles(user)) & STAFF_ROLES)


def same(doc, field):
	"""A field's value as stored, to compare what the browser sends with what is saved."""
	value = doc.get(field)
	fieldtype = doc.meta.get_field(field).fieldtype
	if fieldtype in ("Float", "Currency", "Int", "Percent"):
		return flt(value)
	if fieldtype == "Date":
		return str(getdate(value)) if value else ""
	return cstr(value).strip()


# Distributors never see a client's cart (docs/specs/hotel-cart.md): its orders are Draft


def get_permission_query_conditions(user=None):
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import is_distributor_only

	if not is_distributor_only(user or frappe.session.user):
		return ""
	return "`tabHAT Order Request`.status != 'Draft'"


def has_permission(doc, ptype=None, user=None):
	from hat.hatix.doctype.hat_quote_request.hat_quote_request import is_distributor_only

	return not (doc.status == "Draft" and is_distributor_only(user or frappe.session.user))


def minimum_order_warning(order):
	"""Text when an order is below its distributor's Minimum Order (a warning, never a block)."""
	minimum = flt(frappe.db.get_value("Supplier", order.distributor, "hat_minimum_order"))
	if minimum and flt(order.total_amount) < minimum:
		return _("{0}: {1} is below the minimum order of {2}").format(
			order.distributor_name or order.distributor,
			frappe.format(order.total_amount, "Currency"),
			frappe.format(minimum, "Currency"),
		)


@frappe.whitelist()
def confirm_receipt(order: str, lines: str | list | None = None):
	"""Delivered in Part: the client enters what arrived. `lines` is [{name, received_qty,
	receipt_note}] (a line left out arrived in full). Then the order is Completed."""
	from frappe.model.workflow import apply_workflow

	doc = frappe.get_doc("HAT Order Request", order)
	doc.check_permission("write")
	frappe.flags.hat_received = {line["name"]: line for line in frappe.parse_json(lines or "[]")}
	if not any(
		flt(frappe.flags.hat_received.get(item.name, {}).get("received_qty", item.qty)) < flt(item.qty)
		for item in doc.items
	):
		frappe.flags.hat_received = None
		frappe.throw(_("Nothing came short. Lower the Received quantity, or use Confirm Receipt."))
	try:
		return apply_workflow(doc.as_dict(), "Delivered in Part")
	finally:
		frappe.flags.hat_received = None
