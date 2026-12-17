# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.workflow import apply_workflow
from frappe.utils import add_days, flt, get_datetime, getdate, now_datetime, nowdate
from frappe.utils.nestedset import get_ancestors_of, get_descendants_of

from hat.clients import check_serves, client_sector, serving, validate_client
from hat.contracts import check_can_sell, selling_filters
from hat.hatix.doctype.hat_listing.hat_listing import (
	STAFF_ROLES,
	get_user_hotel,
	is_hotel_only,
	resolve_hotel,
)
from hat.hatix.doctype.hat_partnership.hat_partnership import (
	validate_party_group,
)
from hat.notifications import notify, users_of

LINE_FIELDS = ("item", "item_group", "description", "qty", "uom")


class HATQuoteRequest(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from hat.hatix.doctype.hat_quote_request_item.hat_quote_request_item import (
			HATQuoteRequestItem,
		)

		client_sector: DF.Link | None
		client_type: DF.Link | None
		delivery_address: DF.Link | None
		hotel: DF.Link
		hotel_city: DF.Data | None
		hotel_name: DF.Data | None
		hotel_stars: DF.Data | None
		items: DF.Table[HATQuoteRequestItem]
		notes: DF.Text | None
		quote_count: DF.Int
		quote_deadline: DF.Datetime
		required_by: DF.Date | None
		status: DF.Literal["Draft", "Open", "Closed", "Awarded", "Cancelled"]
		territory: DF.Link | None
		title: DF.Data
	# end: auto-generated types

	_DOCTYPE_NAME = "HAT Quote Request"

	def validate(self):
		validate_client(self.hotel)
		if self.request_kind == "Project":
			if not self.parts:
				frappe.throw(_("Add at least one part to the project"))
			if self.start_date and self.end_date and getdate(self.end_date) < getdate(self.start_date):
				frappe.throw(_("The end date is before the start date"))
		else:
			self.set("parts", [])
			if not self.items:
				frappe.throw(_("Add at least one product"))
		for row in self.items:
			if frappe.db.get_value("Item Group", row.item_group, "is_group"):
				frappe.throw(
					_("Row {0}: {1} is a category; choose one of its product groups").format(
						row.idx, frappe.bold(row.item_group)
					)
				)
			if flt(row.qty) <= 0:
				frappe.throw(_("Row {0}: enter a quantity").format(row.idx))
		for part in self.parts:
			if part.item_group and frappe.db.get_value("Item Group", part.item_group, "is_group"):
				frappe.throw(
					_("Part {0}: {1} is a category; choose one of its groups").format(
						part.idx, frappe.bold(part.item_group)
					)
				)
			if flt(part.qty) < 0:
				frappe.throw(_("Part {0}: the quantity can't be negative").format(part.idx))
		self.validate_invited_distributors()
		self.validate_lines_locked()

	def validate_invited_distributors(self):
		if self.audience != "Selected":
			self.set("invited_distributors", [])
			return
		seen = set()
		before = self.get_doc_before_save()
		invited = {r.distributor for r in before.invited_distributors} if before else set()
		for row in list(self.invited_distributors):
			if row.distributor in seen:
				self.remove(row)
				continue
			seen.add(row.distributor)
			validate_party_group("Supplier", row.distributor, "Distributor")
			check_serves(row.distributor, self.hotel)
			if row.distributor not in invited:
				check_can_sell(row.distributor)

	def validate_lines_locked(self):
		"""Distributors quote on the request as published, so its products and parts only change
		before it is published. Hatix and the hotel may still set a part's category, and the
		hotel may invite more distributors (they are notified); nobody can be uninvited."""
		before = self.get_doc_before_save()
		if not before or before.status in ("Draft", "With Hatix"):
			return
		if lines(before) != lines(self):
			frappe.throw(_("Products can only be changed while the request is a Draft"))
		if part_lines(before) != part_lines(self):
			frappe.throw(_("Parts can only be changed while the request is a Draft"))
		if before.audience != self.audience:
			frappe.throw(_("Who receives the request can't change once it is published"))
		invited_before = {row.distributor for row in before.invited_distributors}
		invited = {row.distributor for row in self.invited_distributors}
		if invited_before - invited:
			frappe.throw(_("A distributor can't be removed once the request is published"))
		self.flags.newly_invited = invited - invited_before

	def on_update(self):
		if self.flags.newly_invited and self.status == "Open":
			self.notify_distributors(receiving_distributors(self.flags.newly_invited))

	def needs_hatix(self):
		"""An open project with parts that have no category: Hatix sets them with the hotel."""
		return (
			self.request_kind == "Project"
			and self.audience != "Selected"
			and any(not part.item_group for part in self.parts)
		)

	@frappe.whitelist()
	def publish(self) -> None:
		self.check_permission("write")
		if self.status not in ("Draft", "With Hatix"):
			frappe.throw(_("Only a Draft request can be published"))
		if get_datetime(self.quote_deadline) <= now_datetime():
			frappe.throw(_("Set Quotes Due By to a time in the future"))
		if self.needs_hatix():
			if self.status == "With Hatix":
				frappe.throw(_("Set a category on every part before publishing"))
			self.status = "With Hatix"
			self.save()
			from hat.website import notify_staff

			notify_staff(
				self,
				_("Project from {0} needs categories: {1}").format(self.hotel_name, self.title),
			)
			frappe.msgprint(
				_("Sent to Hatix: we help you choose the categories of the parts, then publish it."),
				alert=True,
				indicator="blue",
			)
			return
		distributors = get_request_distributors(self)
		if self.audience == "Selected" and not distributors:
			frappe.throw(_("None of the chosen distributors can receive requests yet"))
		self.status = "Open"
		self.save()
		self.notify_distributors(distributors)
		frappe.msgprint(
			_("Published to {0} distributors").format(len(distributors)),
			alert=True,
			indicator="green",
		)

	@frappe.whitelist()
	def get_reach(self) -> dict:
		"""Before publishing: how many distributors receive the request, and which products or
		parts reach nobody (or, for Selected, which chosen distributors can't receive it)."""
		self.check_permission("read")
		sector = client_sector(self.hotel)
		if self.audience == "Selected":
			receiving = set(
				receiving_distributors({row.distributor for row in self.invited_distributors}, sector)
			)
			return {
				"audience": "Selected",
				"total": len(receiving),
				"not_receiving": [
					row.distributor_name or row.distributor
					for row in self.invited_distributors
					if row.distributor not in receiving
				],
			}
		everyone, rows = set(), []
		for kind, label, group in [("Part", part.title, part.item_group) for part in self.parts] + [
			("Product", row.description, row.item_group) for row in self.items
		]:
			distributors = get_matching_distributors([group], sector) if group else []
			everyone.update(distributors)
			rows.append({"kind": kind, "label": label, "category": group, "count": len(distributors)})
		return {"audience": "Open", "total": len(everyone), "rows": rows}

	def notify_distributors(self, distributors):
		subject = (
			_("New project from {0}: {1}")
			if self.request_kind == "Project"
			else _("New quote request from {0}: {1}")
		)
		notify(users_of("Supplier", distributors), self, subject.format(self.hotel_name, self.title))

	@frappe.whitelist()
	def close(self) -> None:
		self.check_permission("write")
		if self.status != "Open":
			frappe.throw(_("Only an Open request can be closed"))
		self.status = "Closed"
		self.save()

	@frappe.whitelist()
	def cancel_request(self) -> None:
		self.check_permission("write")
		if self.status not in ("Draft", "With Hatix", "Open", "Closed"):
			frappe.throw(_("A {0} request cannot be cancelled").format(_(self.status)))
		self.status = "Cancelled"
		self.save()

	@frappe.whitelist()
	def get_comparison(self) -> dict:
		"""Submitted quotes with their offers per product line and per part, for the hotel to compare."""
		self.check_permission("write")
		quotes = frappe.get_all(
			"HAT Quote",
			filters={"quote_request": self.name, "status": ("in", ("Submitted", "Awarded", "Not Awarded"))},
			fields=[
				"name",
				"distributor",
				"distributor_name",
				"delivery_days",
				"valid_until",
				"total_amount",
				"whole_project_price",
				"only_whole",
			],
			order_by="total_amount asc",
		)
		offers = get_quote_offers([q.name for q in quotes])
		part_offers = get_part_offers([q.name for q in quotes])
		for quote in quotes:
			quote.rating = frappe.db.get_value("Supplier", quote.distributor, "hat_average_rating")
			# {request line: [variant offers, cheapest first]}
			quote.offers = offers.get(quote.name, {})
			# {request part: offer}
			quote.part_offers = part_offers.get(quote.name, {})
		return {
			"kind": self.request_kind,
			"lines": [
				{
					"name": row.name,
					"description": row.description,
					"qty": row.qty,
					"uom": row.uom,
					"awarded_quote": row.awarded_quote,
					"awarded_quote_item": row.awarded_quote_item,
				}
				for row in self.items
			],
			"parts": [
				{
					"name": part.name,
					"title": part.title,
					"description": part.description,
					"qty": part.qty,
					"uom": part.uom,
					"item_group": part.item_group,
					"awarded_quote": part.awarded_quote,
				}
				for part in self.parts
			],
			"quotes": quotes,
		}

	@frappe.whitelist()
	def award(
		self, awards: dict | None = None, parts: dict | None = None, whole: str | None = None
	) -> list[str]:
		"""Award the request and send one order per winning distributor.

		awards: {product line: quote line} — one variant per product; a quote name is accepted
		for a line it offers only one variant for.
		parts: {project part: quote} — each part to one quote.
		whole: a quote that gets every part at its whole-project price (then `parts` is ignored)."""
		self.check_permission("write")
		awards = frappe.parse_json(awards) if isinstance(awards, str) else awards or {}
		parts = frappe.parse_json(parts) if isinstance(parts, str) else parts or {}
		if self.status not in ("Open", "Closed"):
			frappe.throw(_("Only an Open or Closed request can be awarded"))
		quotes = {
			q.name: q
			for q in frappe.get_all(
				"HAT Quote",
				filters={"quote_request": self.name, "status": "Submitted"},
				fields=["name", "distributor", "whole_project_price", "only_whole"],
			)
		}
		offers = get_quote_offers(list(quotes))
		won = {}

		def winner(quote):
			return won.setdefault(quote, frappe._dict(rows=[], parts=[], whole=False))

		for row in self.items:
			choice = awards.get(row.name)
			if not choice:
				continue
			offer = find_offer(offers, row.name, choice)
			if not offer:
				frappe.throw(
					_("Row {0}: {1} is not a priced offer for this product in a submitted quote").format(
						row.idx, choice
					)
				)
			row.awarded_quote = offer.quote
			row.awarded_distributor = quotes[offer.quote].distributor
			row.awarded_rate = offer.rate
			row.awarded_variant = offer.variant
			row.awarded_listing = offer.listing
			row.awarded_quote_item = offer.name
			winner(offer.quote).rows.append(row)

		part_offers = get_part_offers(list(quotes))
		if whole:
			if whole not in quotes or not flt(quotes[whole].whole_project_price):
				frappe.throw(_("{0} has no price for the whole project").format(whole))
			for part, price in zip(
				self.parts,
				whole_project_split(self.parts, part_offers.get(whole, {}), quotes[whole]),
				strict=True,
			):
				self.award_part(part, quotes[whole], price)
			winner(whole).parts.extend(self.parts)
			winner(whole).whole = True
		else:
			for part in self.parts:
				choice = parts.get(part.name)
				if not choice:
					continue
				offer = part_offers.get(choice, {}).get(part.name)
				if choice not in quotes or not offer:
					frappe.throw(
						_("Part {0}: {1} has no price for {2}").format(
							part.idx, choice, frappe.bold(part.title)
						)
					)
				if quotes[choice].only_whole:
					frappe.throw(
						_("Part {0}: {1} takes this project only as a whole").format(part.idx, choice)
					)
				self.award_part(part, quotes[choice], offer.price)
				winner(choice).parts.append(part)
		if not won:
			frappe.throw(_("Choose a quote for at least one product or part"))
		for quote in won.values():
			for part in quote.parts:
				if not part.item_group:
					frappe.throw(
						_(
							"Part {0}: {1} has no category yet. Set it (Hatix can help) before the award."
						).format(part.idx, frappe.bold(part.title))
					)

		self.status = "Awarded"
		# the hotel may not write the award fields directly; this method sets them
		self.flags.ignore_permissions = True
		self.save()

		orders = [self.make_order(quotes[quote], result) for quote, result in won.items()]
		for name, quote in quotes.items():
			frappe.db.set_value("HAT Quote", name, "status", "Awarded" if name in won else "Not Awarded")
			notify(
				users_of("Supplier", [quote.distributor]),
				frappe.get_doc("HAT Quote", name),
				_("{0}: your quote was awarded").format(self.title)
				if name in won
				else _("{0}: your quote was not selected").format(self.title),
			)
		return orders

	@staticmethod
	def award_part(part, quote, price):
		part.awarded_quote = quote.name
		part.awarded_distributor = quote.distributor
		part.awarded_price = price

	def make_order(self, quote, result):
		order = frappe.new_doc("HAT Order Request")
		order.update(
			{
				"request_type": "Order",
				"hotel": self.hotel,
				"distributor": quote.distributor,
				"required_by": self.required_by or self.start_date,
				"delivery_address": self.delivery_address,
				"quote_request": self.name,
				"quote": quote.name,
				"notes": (
					_("Whole project awarded from {0}")
					if result.whole
					else _("Awarded from quote request {0}")
				).format(self.name),
			}
		)
		for part in result.parts:
			amount = f" ({flt(part.qty):g} {_(part.uom or '')})".rstrip() if flt(part.qty) else ""
			order.append(
				"items",
				{
					"item_group": part.item_group,
					"description": f"{part.title}{amount}: {part.description}",
					"qty": 1,
					"rate": part.awarded_price,
				},
			)
		for row in result.rows:
			variant = row.awarded_variant
			order.append(
				"items",
				{
					"listing": row.awarded_listing,
					"item": row.item,
					"item_group": row.item_group,
					"description": f"{row.description} ({variant})"
					if variant and variant.lower() != (row.description or "").lower()
					else row.description,
					"qty": row.qty,
					"uom": row.uom,
					"rate": row.awarded_rate,
				},
			)
		order.insert()
		apply_workflow(order, "Send to Distributor")
		return order.name


def lines(doc):
	return [tuple(row.get(f) for f in LINE_FIELDS) for row in doc.items]


def part_lines(doc):
	# a blank quantity reads back as 0 once saved
	return [(row.title, row.description, flt(row.qty), row.uom or None) for row in doc.parts]


def get_part_offers(quotes):
	"""{quote: {request part: offer}} for the parts each quote prices."""
	if not quotes:
		return {}
	offers = {}
	for row in frappe.get_all(
		"HAT Quote Part",
		filters={"parent": ("in", quotes), "parenttype": "HAT Quote", "can_supply": 1, "price": (">", 0)},
		fields=["name", "parent", "request_part", "price", "included"],
	):
		offers.setdefault(row.parent, {})[row.request_part] = frappe._dict(
			name=row.name, quote=row.parent, price=flt(row.price), included=row.included
		)
	return offers


def whole_project_split(parts, offers, quote):
	"""The whole-project price shared over the parts in proportion to the quote's part prices,
	so each order line (and its commission) keeps its category. Rounding goes to the last part."""
	whole = flt(quote.whole_project_price)
	prices = [flt(offers.get(part.name).price) if offers.get(part.name) else 0 for part in parts]
	total = sum(prices)
	if not total:
		shares = [flt(whole / len(parts), 2)] * len(parts)
	else:
		shares = [flt(whole * price / total, 2) for price in prices]
	shares[-1] = flt(whole - sum(shares[:-1]), 2)
	return shares


def get_quote_offers(quotes):
	"""{quote: {request line: [offers, cheapest first]}} for the variants each quote can supply."""
	if not quotes:
		return {}
	offers = {}
	for row in frappe.get_all(
		"HAT Quote Item",
		filters={"parent": ("in", quotes), "parenttype": "HAT Quote", "can_supply": 1, "rate": (">", 0)},
		fields=["name", "parent", "request_item", "rate", "listing", "variant", "remarks", "idx"],
		order_by="rate asc, idx asc",
	):
		offers.setdefault(row.parent, {}).setdefault(row.request_item, []).append(
			frappe._dict(
				name=row.name,
				quote=row.parent,
				rate=flt(row.rate),
				listing=row.listing,
				variant=row.variant,
				remarks=row.remarks,
			)
		)
	return offers


def find_offer(offers, line, choice):
	"""The offer the hotel chose for a request line: a quote line name, or a quote with one offer."""
	for lines in offers.values():
		for offer in lines.get(line, []):
			if offer.name == choice:
				return offer
	line_offers = offers.get(choice, {}).get(line, [])
	return line_offers[0] if len(line_offers) == 1 else None


def receiving_distributors(distributors, sector=None):
	"""Of these distributors, the ones that may receive quote requests and projects: those that may
	sell (the badge, and an active contract when Hatix Settings require one, docs/specs/contracts.md).
	With `sector`, only those that serve clients of that sector (docs/specs/clients.md)."""
	if not distributors:
		return []
	return serving(
		frappe.get_all(
			"Supplier",
			filters={
				"name": ("in", list(distributors)),
				"supplier_group": "Distributor",
				"disabled": 0,
				**selling_filters(),
			},
			pluck="name",
		),
		sector,
	)


def get_request_distributors(doc):
	"""Who receives a request: the distributors the hotel chose, or every distributor matching
	its products' and parts' categories."""
	sector = client_sector(doc.hotel)
	if doc.audience == "Selected":
		return receiving_distributors({row.distributor for row in doc.invited_distributors}, sector)
	groups = [row.item_group for row in doc.items] + [
		part.item_group for part in doc.parts if part.item_group
	]
	return get_matching_distributors(groups, sector)


def get_matching_distributors(item_groups, sector=None):
	"""Receiving distributors that supply any of these groups: by Categories Supplied
	(the group or a parent of it) or by a listing in the group. With `sector`, only those serving it."""
	item_groups = [g for g in item_groups if g]
	if not item_groups:
		return []
	groups = {g for group in item_groups for g in (group, *get_ancestors_of("Item Group", group))}
	candidates = set(
		frappe.get_all(
			"HAT Category",
			filters={"parenttype": "Supplier", "item_group": ("in", list(groups))},
			pluck="parent",
		)
	) | set(
		frappe.get_all("HAT Listing", filters={"item_group": ("in", list(item_groups))}, pluck="distributor")
	)
	return receiving_distributors(candidates, sector)


def get_distributor_groups(distributor):
	"""Every product group a distributor can quote on."""
	groups = set(frappe.get_all("HAT Listing", filters={"distributor": distributor}, pluck="item_group"))
	for category in frappe.get_all(
		"HAT Category", filters={"parenttype": "Supplier", "parent": distributor}, pluck="item_group"
	):
		groups.add(category)
		groups.update(get_descendants_of("Item Group", category))
	return groups


def get_user_distributors(user):
	return frappe.get_all("User Permission", filters={"user": user, "allow": "Supplier"}, pluck="for_value")


def is_distributor_only(user):
	roles = set(frappe.get_roles(user))
	return "Distributor" in roles and not roles & STAFF_ROLES


@frappe.whitelist()
def make_quote(quote_request: str, distributor: str | None = None) -> str:
	"""The distributor's quote for a request: the existing one, or a new draft pre-filled with
	the distributor's marketplace prices."""
	request = frappe.get_doc("HAT Quote Request", quote_request)
	request.check_permission("read")
	if not distributor:
		distributors = get_user_distributors(frappe.session.user)
		if len(distributors) != 1:
			frappe.throw(_("Select the distributor to quote for"))
		distributor = distributors[0]
	existing = frappe.db.get_value(
		"HAT Quote",
		{"quote_request": quote_request, "distributor": distributor, "status": ("!=", "Withdrawn")},
	)
	if existing:
		return existing
	quote = frappe.new_doc("HAT Quote")
	quote.update(
		{
			"quote_request": quote_request,
			"distributor": distributor,
			"delivery_days": frappe.db.get_value(
				"HAT Listing", {"distributor": distributor}, "lead_time_days"
			),
			"valid_until": add_days(nowdate(), 30),
		}
	)
	# HATQuote.sync_lines copies the request's lines, priced from the distributor's listings
	quote.insert()
	return quote.name


@frappe.whitelist(methods=["POST"])
def add_to_quote_request(item: str, qty: float, hotel: str | None = None) -> str:
	"""Add a product to the hotel's draft quote request, creating it if needed."""
	hotel = resolve_hotel(hotel)
	if not hotel:
		frappe.throw(_("Select the client you are asking for"))
	draft = frappe.get_list(
		"HAT Quote Request",
		filters={"hotel": hotel, "status": "Draft"},
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	if draft:
		request = frappe.get_doc("HAT Quote Request", draft[0])
	else:
		request = frappe.new_doc("HAT Quote Request")
		request.update(
			{
				"hotel": hotel,
				"title": _("Quote request {0}").format(frappe.format(nowdate(), "Date")),
				"quote_deadline": add_days(now_datetime(), 3),
			}
		)
	row = next((r for r in request.items if r.item == item), None)
	if row:
		row.qty = flt(row.qty) + flt(qty)
	else:
		values = frappe.db.get_value("Item", item, ["item_name", "item_group", "stock_uom"], as_dict=True)
		request.append(
			"items",
			{
				"item": item,
				"item_group": values.item_group,
				"description": values.item_name,
				"qty": flt(qty),
				"uom": values.stock_uom,
			},
		)
	request.save()
	return request.name


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def distributor_query(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | None
) -> list[tuple[str, str]]:
	"""Distributors a client can send a request to: receiving ones that serve the client's sector
	(`filters.hotel`, else the user's own client). The standard search filters on Supplier.disabled,
	a field clients may not read, so they search here."""
	frappe.has_permission("HAT Quote Request", "create", throw=True)
	client = (filters or {}).get("hotel") or get_user_hotel()
	names = receiving_distributors(
		frappe.get_all(
			"Supplier",
			filters={"supplier_group": "Distributor"},
			or_filters={"name": ("like", f"%{txt}%"), "supplier_name": ("like", f"%{txt}%")},
			pluck="name",
			ignore_permissions=True,
		),
		client_sector(client) if client and frappe.has_permission("Customer", "read", client) else None,
	)
	rows = frappe.get_all(
		"Supplier",
		filters={"name": ("in", names or [""])},
		fields=["name", "supplier_name"],
		order_by="supplier_name asc",
		start=start,
		page_length=page_len,
		ignore_permissions=True,
	)
	return [(row.name, row.supplier_name) for row in rows]


@frappe.whitelist()
def get_questions(quote_request: str) -> list[dict]:
	"""Questions and site-visit requests on a request. The hotel and Hatix see all of them, with
	who asked. A distributor sees its own, and the answered questions of others without their name."""
	request = frappe.get_doc("HAT Quote Request", quote_request)
	request.check_permission("read")
	rows = frappe.get_all(
		"HAT Quote Question",
		filters={"quote_request": quote_request},
		fields=[
			"name",
			"kind",
			"distributor",
			"question",
			"preferred_date",
			"status",
			"answer",
			"answered_on",
		],
		order_by="creation asc",
	)
	if not is_distributor_only(frappe.session.user):
		for row in rows:
			row.distributor_name = frappe.db.get_value("Supplier", row.distributor, "supplier_name")
		return rows
	mine = set(get_user_distributors(frappe.session.user))
	visible = []
	for row in rows:
		own = row.distributor in mine
		if own or (row.kind == "Question" and row.status == "Answered"):
			row.own = own
			if not own:
				row.distributor = None
			visible.append(row)
	return visible


@frappe.whitelist(methods=["POST"])
def ask_question(
	quote_request: str,
	question: str,
	kind: str = "Question",
	preferred_date: str | None = None,
	distributor: str | None = None,
) -> str:
	"""A distributor asks the hotel a question, or asks for a site visit, while the request is open."""
	request = frappe.get_doc("HAT Quote Request", quote_request)
	request.check_permission("read")
	if request.status != "Open":
		frappe.throw(_("Questions can only be asked while the request is open"))
	if kind not in ("Question", "Site Visit"):
		frappe.throw(_("Unknown kind of question"))
	if kind == "Site Visit" and request.site_visit == "Not needed":
		frappe.throw(_("This request has no site visit"))
	if not (question or "").strip():
		frappe.throw(_("Write your question"))
	mine = get_user_distributors(frappe.session.user)
	if distributor and is_distributor_only(frappe.session.user) and distributor not in mine:
		frappe.throw(_("You can only ask for your own company"), frappe.PermissionError)
	distributor = distributor or (mine[0] if len(mine) == 1 else None)
	if not distributor:
		frappe.throw(_("Select the distributor asking"))
	doc = frappe.get_doc(
		{
			"doctype": "HAT Quote Question",
			"quote_request": quote_request,
			"kind": kind,
			"distributor": distributor,
			"question": question.strip(),
			"preferred_date": preferred_date if kind == "Site Visit" else None,
		}
	).insert(ignore_permissions=True)
	notify(
		users_of("Customer", [request.hotel]),
		request,
		(
			_("{0}: a distributor asks for a site visit")
			if kind == "Site Visit"
			else _("{0}: a distributor asked a question")
		).format(request.title),
	)
	return doc.name


@frappe.whitelist(methods=["POST"])
def answer_question(question: str, answer: str) -> None:
	"""The hotel (or Hatix) answers. A question's answer goes to every distributor receiving the
	request; a site visit's answer only to the distributor that asked."""
	doc = frappe.get_doc("HAT Quote Question", question)
	request = frappe.get_doc("HAT Quote Request", doc.quote_request)
	request.check_permission("write")
	if not (answer or "").strip():
		frappe.throw(_("Write your answer"))
	doc.answer = answer.strip()
	doc.status = "Answered"
	doc.answered_by = frappe.session.user
	doc.answered_on = now_datetime()
	doc.save(ignore_permissions=True)
	if doc.kind == "Site Visit":
		distributors = [doc.distributor]
	else:
		quoted = frappe.get_all(
			"HAT Quote", filters={"quote_request": request.name}, pluck="distributor", distinct=True
		)
		distributors = set(get_request_distributors(request)) | set(quoted)
	notify(
		users_of("Supplier", distributors),
		request,
		(
			_("{0}: your site visit request was answered")
			if doc.kind == "Site Visit"
			else _("{0}: the client answered a question")
		).format(request.title),
	)


def close_expired_requests():
	"""Hourly: stop taking quotes once the deadline has passed."""
	for name in frappe.get_all(
		"HAT Quote Request", filters={"status": "Open", "quote_deadline": ("<", now_datetime())}, pluck="name"
	):
		frappe.db.set_value("HAT Quote Request", name, "status", "Closed")


def get_permission_query_conditions(user=None):
	"""Distributors see published requests sent to everyone in their groups, requests they were
	invited to, and any request they quoted."""
	user = user or frappe.session.user
	if not is_distributor_only(user):
		return ""
	distributors = get_user_distributors(user)
	if not distributors:
		return "1=0"
	table = "`tabHAT Quote Request`"
	quoted = ("{0}.name in (select quote_request from `tabHAT Quote` where distributor in ({1}))").format(
		table, ", ".join(frappe.db.escape(d) for d in distributors)
	)
	receiving = receiving_distributors(distributors)
	if not receiving:
		return f"({quoted})"
	published = f"{table}.status in ('Open', 'Closed', 'Awarded')"
	invited = (
		"{0}.audience = 'Selected' and exists (select 1 from `tabHAT Quote Request Distributor` qrd "
		"where qrd.parent = {0}.name and qrd.distributor in ({1}))"
	).format(table, ", ".join(frappe.db.escape(d) for d in receiving))
	conditions = [f"({published} and {invited})", f"({quoted})"]
	groups = {g for d in receiving for g in get_distributor_groups(d)}
	if groups:
		in_groups = ", ".join(frappe.db.escape(g) for g in groups)
		conditions.append(
			f"({published} and ifnull({table}.audience, 'Open') != 'Selected' and ("
			f"exists (select 1 from `tabHAT Quote Request Item` qri where qri.parent = {table}.name "
			f"and qri.item_group in ({in_groups})) or "
			f"exists (select 1 from `tabHAT Quote Request Part` qrp where qrp.parent = {table}.name "
			f"and qrp.item_group in ({in_groups}))))"
		)
	return "(" + " or ".join(conditions) + ")"


def has_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if not is_distributor_only(user):
		return True
	distributors = get_user_distributors(user)
	if frappe.db.exists(
		"HAT Quote", {"quote_request": doc.name, "distributor": ("in", distributors or [""])}
	):
		return True
	if doc.status not in ("Open", "Closed", "Awarded"):
		return False
	receiving = receiving_distributors(distributors)
	if doc.audience == "Selected":
		return bool({row.distributor for row in doc.invited_distributors} & set(receiving))
	requested = {row.item_group for row in doc.items} | {p.item_group for p in doc.parts if p.item_group}
	return any(requested & get_distributor_groups(d) for d in receiving)


def get_quote_permission_query_conditions(user=None):
	"""Hotels see quotes once submitted, never a distributor's draft."""
	user = user or frappe.session.user
	if is_hotel_only(user):
		return "`tabHAT Quote`.status != 'Draft'"
	return ""


def has_quote_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if is_hotel_only(user):
		return doc.status != "Draft"
	return True
