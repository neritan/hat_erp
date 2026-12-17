# Copyright (c) 2026, HAT and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Sum
from frappe.utils import cint, flt, getdate, today
from frappe.utils.html_utils import sanitize_html
from frappe.utils.nestedset import get_ancestors_of

from hat.clients import check_serves, client_sector, is_client, serves, serving_condition
from hat.contracts import can_sell, check_can_sell, selling_condition, selling_filters
from hat.hatix.doctype.hat_partnership.hat_partnership import (
	get_active_partnership,
	validate_party_group,
)
from hat.hatix.doctype.hat_partnership.hat_partnership import (
	hidden_from as partnerships_hidden,
)
from hat.setup.catalogue import CATEGORY_CODES
from hat.verification import badge_name

MARKETPLACE_CURRENCY = "ALL"
MAX_GALLERY_IMAGES = 10
DOCUMENT_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "webp"}
MIN_DESCRIPTION_LENGTH = 100
INSIGHT_DAYS = 30
CERTIFICATE_FIELDS = ("certification", "certificate_number", "valid_until", "document")
DISCOUNT_FIELDS = ["discount_percentage", "discount_from", "discount_until", "discount_units"]
# Orders that count as ordered for a limited discount: sent to the distributor and not turned down
ORDERED_STATES = ("Sent", "Quoted", "Accepted", "Delivered", "Completed")
STAFF_ROLES = {"HAT Staff", "System Manager", "Administrator"}


class HATListing(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from hat.hatix.doctype.hat_listing_allergen.hat_listing_allergen import (
			HATListingAllergen,
		)
		from hat.hatix.doctype.hat_listing_attribute.hat_listing_attribute import (
			HATListingAttribute,
		)
		from hat.hatix.doctype.hat_listing_certification.hat_listing_certification import (
			HATListingCertification,
		)
		from hat.hatix.doctype.hat_listing_dietary_tag.hat_listing_dietary_tag import (
			HATListingDietaryTag,
		)
		from hat.hatix.doctype.hat_listing_image.hat_listing_image import (
			HATListingImage,
		)
		from hat.hatix.doctype.hat_listing_price_tier.hat_listing_price_tier import (
			HATListingPriceTier,
		)

		allergens: DF.TableMultiSelect[HATListingAllergen]
		attribute_values: DF.Table[HATListingAttribute]
		availability: DF.Literal["Available", "Out of Stock"]
		barcode: DF.Data | None
		brand: DF.Link | None
		certifications: DF.Table[HATListingCertification]
		completeness: DF.Percent
		country_of_origin: DF.Link | None
		currency: DF.Link | None
		data_sheet: DF.Attach | None
		description: DF.TextEditor | None
		dietary_tags: DF.TableMultiSelect[HATListingDietaryTag]
		discount_from: DF.Date | None
		discount_percentage: DF.Percent
		discount_units: DF.Float
		discount_until: DF.Date | None
		distributor: DF.Link
		distributor_name: DF.Data | None
		distributor_rating: DF.Rating
		gallery: DF.Table[HATListingImage]
		image: DF.AttachImage | None
		item: DF.Link
		item_group: DF.Link
		item_name: DF.Data | None
		lead_time_days: DF.Int
		may_contain: DF.TableMultiSelect[HATListingAllergen]
		minimum_qty: DF.Float
		no_allergens: DF.Check
		pieces_per_unit: DF.Int
		price: DF.Currency
		price_tiers: DF.Table[HATListingPriceTier]
		price_type: DF.Literal["Fixed Price", "Price on Request", "Price on Quantity"]
		product_kind: DF.Literal["", "Food", "Chemical"]
		published: DF.Check
		safety_data_sheet: DF.Attach | None
		shelf_life_days: DF.Int
		storage: DF.Literal["", "Frozen", "Chilled", "Ambient"]
		title: DF.Data
		uom: DF.Link
	# end: auto-generated types

	_DOCTYPE_NAME = "HAT Listing"

	def validate(self):
		validate_party_group("Supplier", self.distributor, "Distributor")
		self.validate_variant()
		if frappe.db.get_value("Item Group", self.item_group, "is_group"):
			frappe.throw(
				_("{0} is a category; choose one of its product groups").format(frappe.bold(self.item_group))
			)
		if self.price_type == "Price on Quantity":
			self.validate_price_tiers()
		else:
			self.price_tiers = []
		if self.price_type == "Price on Request":
			self.price = 0
		elif flt(self.price) <= 0:
			frappe.throw(_("Enter a price, or set Price Type to Price on Request"))
		if flt(self.minimum_qty) <= 0:
			self.minimum_qty = 1
		self.currency = MARKETPLACE_CURRENCY
		if self.published and not frappe.db.get_value("Supplier", self.distributor, "hat_verified"):
			frappe.throw(
				_(
					"Only distributors with the {0} badge can publish listings. Untick Published to save it, and apply for the badge from the dashboard of {1}."
				).format(_(badge_name()), frappe.bold(self.distributor_name or self.distributor))
			)
		if self.published and not can_sell(self.distributor):
			# Published but not on the marketplace yet: the distributor prepares while its contract
			# is being signed (docs/specs/contracts.md)
			frappe.msgprint(
				_("Clients will see this listing once {0} has an active contract with Hatix.").format(
					frappe.bold(self.distributor_name or self.distributor)
				),
				indicator="orange",
				alert=True,
			)
		self.validate_discount()
		if len(self.gallery) > MAX_GALLERY_IMAGES:
			frappe.throw(_("Add at most {0} more pictures").format(MAX_GALLERY_IMAGES))
		self.validate_certifications()
		self.validate_facts()
		self.completeness = get_completeness(self)["score"]

	def validate_facts(self):
		"""Pack, origin and barcode for every listing; storage, shelf life, dietary tags and
		allergens for food; the safety data sheet for chemicals (docs/specs/listing-facts-insights.md)."""
		self.product_kind = get_product_kind(self.item_group)
		self.barcode = (self.barcode or "").replace(" ", "").strip()
		if self.barcode and not is_valid_gtin(self.barcode):
			frappe.throw(
				_(
					"{0} is not a valid barcode: it needs 8, 12, 13 or 14 digits with a correct check digit"
				).format(frappe.bold(self.barcode))
			)
		if cint(self.pieces_per_unit) < 0 or cint(self.shelf_life_days) < 0:
			frappe.throw(_("Pieces per unit and shelf life can't be negative"))
		if self.product_kind != "Food":
			self.storage = None
			self.shelf_life_days = 0
			self.no_allergens = 0
			for table in ("allergens", "may_contain", "dietary_tags"):
				self.set(table, [])
		else:
			for table, field in (
				("allergens", "allergen"),
				("may_contain", "allergen"),
				("dietary_tags", "dietary_tag"),
			):
				seen = set()
				self.set(
					table,
					[r for r in self.get(table) if not (r.get(field) in seen or seen.add(r.get(field)))],
				)
			contains = {r.allergen for r in self.allergens}
			if self.no_allergens and contains:
				frappe.throw(
					_("Untick Contains None of the 14 Allergens, or remove the allergens it contains")
				)
			both = contains & {r.allergen for r in self.may_contain}
			if both:
				frappe.throw(
					_("{0} can't be both in Contains and May Contain Traces").format(
						", ".join(frappe.bold(a) for a in sorted(both))
					)
				)
		if self.product_kind != "Chemical":
			self.safety_data_sheet = None
		for field in ("data_sheet", "safety_data_sheet"):
			url = self.get(field)
			if url and url.rsplit(".", 1)[-1].lower() not in DOCUMENT_EXTENSIONS:
				frappe.throw(
					_("{0} must be a PDF or a picture").format(frappe.bold(_(self.meta.get_label(field))))
				)

	def validate_discount(self):
		"""A discount for everyone, ending on a date or after a number of units, whichever comes first."""
		if self.price_type == "Price on Request" or not flt(self.discount_percentage):
			self.discount_percentage = 0
			self.discount_from = self.discount_until = None
			self.discount_units = 0
			return
		if not 0 < flt(self.discount_percentage) < 100:
			frappe.throw(_("The discount must be more than 0% and less than 100%"))
		if not self.discount_until and flt(self.discount_units) <= 0:
			frappe.throw(_("Set when the discount ends: an end date, a number of units, or both"))
		if flt(self.discount_units) < 0:
			frappe.throw(_("The number of discounted units can't be negative"))
		self.discount_from = self.discount_from or today()
		if self.discount_until and getdate(self.discount_until) < getdate(self.discount_from):
			frappe.throw(_("The discount can't end before it starts"))

	def onload(self):
		if flt(self.discount_percentage):
			self.set_onload("discount", get_listing_discount(self))
		self.set_onload("completeness", get_completeness(self))

	def validate_variant(self):
		"""Attribute values make the listing one variant of its product, e.g. Brioche with
		Type = Burger Plus and Weight = 92 g. Without them the listing is the product itself.

		The listing's own code and title are the variant's code and name."""
		attributes = get_attributes([row.attribute for row in self.attribute_values])
		used = get_used_values(self.item, exclude=self.name)
		seen = set()
		for idx, row in enumerate(self.attribute_values, start=1):
			if row.attribute in seen:
				frappe.throw(_("Attribute {0} is entered twice").format(frappe.bold(row.attribute)))
			seen.add(row.attribute)
			row.attribute_value = attribute_value(attributes[row.attribute], row.attribute_value, used)
			row.idx = idx
		self.validate_one_offer_per_variant()
		self.set_variant_title()

	def set_variant_title(self):
		"""Name the variant after its brand, product and values, e.g. Ronnefeldt Tea Bags Earl Grey,
		unless the distributor wrote their own title."""
		automatic = variant_title(self.brand, self.item_name or self.item, self.attribute_values)
		before = self.get_doc_before_save()
		previous = before and variant_title(
			before.brand, before.item_name or before.item, before.attribute_values
		)
		title = (self.title or "").strip()
		if not title or title in (self.item_name, previous):
			self.title = automatic

	def validate_one_offer_per_variant(self):
		"""One listing per distributor, product, brand and set of attribute values (none for the product itself)."""
		values = variant_key(self.attribute_values)
		others = frappe.get_all(
			"HAT Listing",
			filters={
				"distributor": self.distributor,
				"item": self.item,
				"brand": self.brand or ("is", "not set"),
				"name": ("!=", self.name),
			},
			pluck="name",
		)
		rows = get_listing_rows("HAT Listing Attribute", others)
		other = next((name for name in others if variant_key(rows.get(name, [])) == values), None)
		if not other:
			return
		who, product = frappe.bold(self.distributor_name or self.distributor), frappe.bold(self.item_name)
		if values:
			frappe.throw(
				_("{0} already offers this variant of {1} in listing {2}").format(who, product, other)
			)
		frappe.throw(
			_("{0} already offers {1} in listing {2}. To offer another variant, add its attributes.").format(
				who, product, other
			)
		)

	def validate_certifications(self):
		"""Once per certification; only Hatix staff verify, and a changed certificate needs checking again."""
		before = self.get_doc_before_save()
		old_rows = {row.name: row for row in before.certifications} if before else {}
		is_staff = frappe.session.user == "Administrator" or bool(set(frappe.get_roles()) & STAFF_ROLES)
		seen, expired = set(), []
		for row in self.certifications:
			if row.certification in seen:
				frappe.throw(_("Certification {0} is entered twice").format(frappe.bold(row.certification)))
			seen.add(row.certification)
			old = old_rows.get(row.name)
			if not old and frappe.db.get_value("HAT Certification", row.certification, "disabled"):
				frappe.throw(_("{0} is no longer offered by Hatix").format(frappe.bold(row.certification)))
			if not is_staff:
				changed = not old or any(
					str(old.get(f) or "") != str(row.get(f) or "") for f in CERTIFICATE_FIELDS
				)
				row.verified = 0 if changed else old.verified
			if row.valid_until and getdate(row.valid_until) < getdate(today()):
				expired.append(row.certification)
		if expired:
			frappe.msgprint(
				_("Expired, so not shown to clients: {0}").format(", ".join(frappe.bold(c) for c in expired)),
				indicator="orange",
				alert=True,
			)

	def validate_price_tiers(self):
		"""Sort the ranges; the first one sets the listed price and the minimum order."""
		if not self.price_tiers:
			frappe.throw(_("Add at least one quantity range with its price"))
		self.price_tiers.sort(key=lambda row: flt(row.from_qty))
		seen = set()
		for idx, row in enumerate(self.price_tiers, start=1):
			row.idx = idx
			if flt(row.from_qty) <= 0:
				frappe.throw(_("Price by Quantity row {0}: From Quantity must be more than 0").format(idx))
			if flt(row.price) <= 0:
				frappe.throw(_("Price by Quantity row {0}: enter a price per unit").format(idx))
			if flt(row.from_qty) in seen:
				frappe.throw(
					_("Price by Quantity: two rows start at quantity {0}").format(frappe.bold(row.from_qty))
				)
			seen.add(flt(row.from_qty))
		self.price = self.price_tiers[0].price
		self.minimum_qty = self.price_tiers[0].from_qty


def get_attributes(names):
	"""Item Attribute details by name: whether the values are numbers, and their range."""
	attributes = {
		a.name: a
		for a in frappe.get_all(
			"Item Attribute",
			filters={"name": ("in", [n for n in names if n] or [""])},
			fields=["name", "numeric_values", "from_range", "to_range"],
		)
	}
	for name in names:
		if name not in attributes:
			frappe.throw(_("Choose an attribute from the list, e.g. Type, Weight or Flavour"))
	return attributes


def get_used_values(item, exclude=None):
	"""Attribute values other listings of this product already use, most used first:
	{attribute: [value, ...]}. They keep the spelling the same, so offers can be compared."""
	listings = frappe.get_all(
		"HAT Listing", filters={"item": item, "name": ("!=", exclude or "")}, pluck="name"
	)
	counts = {}
	for rows in get_listing_rows("HAT Listing Attribute", listings).values():
		for row in rows:
			values = counts.setdefault(row.attribute, {})
			values[row.attribute_value] = values.get(row.attribute_value, 0) + 1
	return {
		attribute: sorted(values, key=lambda v: (-values[v], v.casefold()))
		for attribute, values in counts.items()
	}


def attribute_value(attribute, value, used):
	"""The value as other listings of the product spell it; a number in range for numeric attributes."""
	value = (value or "").strip()
	if not value:
		frappe.throw(_("Enter a value for {0}").format(frappe.bold(attribute.name)))
	if attribute.numeric_values:
		number = flt(value)
		if str(value).replace(".", "", 1).lstrip("-").isdigit() and (
			flt(attribute.from_range) <= number <= flt(attribute.to_range)
		):
			return value
		frappe.throw(
			_("{0} must be a number from {1} to {2}").format(
				frappe.bold(attribute.name), attribute.from_range, attribute.to_range
			)
		)
	return next((v for v in used.get(attribute.name, []) if v.casefold() == value.casefold()), value)


def variant_title(brand, product, rows):
	"""Brand, product and values, e.g. Ronnefeldt Tea Bags Earl Grey. The product name is left out
	when a value already says it (Spaghetti, not Spaghetti Spaghetti)."""
	values = [row.attribute_value for row in rows if row.attribute_value]
	names = [name.strip().casefold() for name in (product or "").split("/") if name.strip()]
	if any(name in value.casefold() for name in names for value in values):
		product = None
	return " ".join(part for part in (brand, product, *values) if part)


def variant_key(rows):
	return tuple(sorted((row.attribute, (row.attribute_value or "").casefold()) for row in rows))


def get_listing_rows(child_doctype, listings, fields=("*",)):
	"""Child rows of these listings, {listing: [row, ...]} in their order."""
	rows = {}
	if not listings:
		return rows
	for row in frappe.get_all(
		child_doctype,
		filters={"parenttype": "HAT Listing", "parent": ("in", listings)},
		fields=list(fields),
		order_by="idx asc",
	):
		rows.setdefault(row.parent, []).append(row)
	return rows


def get_valid_certifications(listings):
	"""What hotels see of each listing's certificates: the ones that haven't expired, with the badge."""
	rows = get_listing_rows(
		"HAT Listing Certification",
		listings,
		["parent", "certification", "certificate_number", "valid_until", "document", "verified"],
	)
	names = {row.certification for listing_rows in rows.values() for row in listing_rows}
	badges = {
		c.name: c
		for c in frappe.get_all(
			"HAT Certification",
			filters={"name": ("in", list(names) or [""])},
			fields=["name", "issuer", "logo", "website", "description"],
		)
	}
	today_date = getdate(today())
	result = {}
	for listing, listing_rows in rows.items():
		for row in listing_rows:
			if row.valid_until and getdate(row.valid_until) < today_date:
				continue
			badge = badges.get(row.certification) or {}
			result.setdefault(listing, []).append(
				{
					"certification": row.certification,
					"certificate_number": row.certificate_number,
					"valid_until": row.valid_until,
					"document": row.document,
					"verified": row.verified,
					"issuer": badge.get("issuer"),
					"logo": badge.get("logo"),
					"website": badge.get("website"),
					"description": badge.get("description"),
				}
			)
	return result


@frappe.whitelist()
def get_attribute_options(item: str, listing: str | None = None) -> dict:
	"""Attribute values other listings of this product use, for the listing form."""
	frappe.has_permission("Item", "read", item, throw=True)
	return get_used_values(item, exclude=listing)


def get_listing_rate(listing, hotel, on_date=None, qty=None, order=None):
	"""Price per unit for this hotel: the public price less the better of its partnership discount
	and the listing's own discount.

	With Price on Quantity the public price is the one of the range `qty` falls in (the first
	range when no quantity is given). None for listings priced on request."""
	return get_rate_details(listing, hotel, on_date, qty, order)[0]


def get_rate_details(listing, hotel, on_date=None, qty=None, order=None, also_ordered=0, discount_on=None):
	"""(rate, listing discount % applied). The listing discount applies when it is bigger than the
	partnership discount and, for a limited one, when all `qty` units (plus `also_ordered` on other
	lines of the same order) fit in what is left. `order` is left out of the units already ordered,
	so re-pricing it doesn't count it twice; `discount_on` is the day the discount must run on."""
	if listing.price_type == "Price on Request":
		return None, 0
	price = flt(listing.price)
	if listing.price_type == "Price on Quantity" and qty is not None:
		price = tier_price(get_price_tiers(listing), qty) or price
	partner = get_partner_discount(listing, hotel, on_date)
	discount = get_listing_discount(listing, discount_on or on_date, order)
	own = 0
	if discount and discount["percentage"] > partner:
		left = discount["units_left"]
		if left is None or flt(qty if qty is not None else 1) + flt(also_ordered) <= left:
			own = discount["percentage"]
	return price * (100 - max(partner, own)) / 100, own


def get_listing_discount(listing, on_date=None, order=None):
	"""The listing's discount if it is running on `on_date`: percentage, end date, units left."""
	listing = frappe._dict(listing.as_dict() if isinstance(listing, Document) else listing)
	if any(field not in listing for field in DISCOUNT_FIELDS):
		listing.update(frappe.db.get_value("HAT Listing", listing.name, DISCOUNT_FIELDS, as_dict=True) or {})
	if not flt(listing.discount_percentage):
		return None
	day = getdate(on_date or today())
	if listing.discount_from and day < getdate(listing.discount_from):
		return None
	if listing.discount_until and day > getdate(listing.discount_until):
		return None
	units_left = None
	if flt(listing.discount_units) > 0:
		units_left = flt(listing.discount_units) - get_discounted_units(listing, order)
		if units_left <= 0:
			return None
	return {
		"percentage": flt(listing.discount_percentage),
		"until": listing.discount_until,
		"units_left": units_left,
	}


def get_discounted_units(listing, exclude_order=None):
	"""Units ordered with the listing's discount since it started, in orders sent to the distributor."""
	item, order = frappe.qb.DocType("HAT Order Request Item"), frappe.qb.DocType("HAT Order Request")
	query = (
		frappe.qb.from_(item)
		.join(order)
		.on(item.parent == order.name)
		.select(Sum(item.qty))
		.where(
			(item.parenttype == "HAT Order Request")
			& (item.listing == listing.name)
			& (item.listing_discount > 0)
			& (order.status.isin(ORDERED_STATES))
		)
	)
	if listing.discount_from:
		query = query.where(order.transaction_date >= listing.discount_from)
	if exclude_order:
		query = query.where(order.name != exclude_order)
	return flt(query.run()[0][0])


def get_partner_discount(listing, hotel, on_date=None):
	"""The hotel's partnership discount % with this distributor, if it covers the listing's category."""
	partnership = hotel and get_active_partnership(listing.distributor, hotel, on_date or today())
	if partnership and partnership_covers(partnership.name, listing.item_group):
		return flt(partnership.discount_percentage)
	return 0


def get_price_tiers(listing):
	"""[(from_qty, price), ...] sorted by quantity, from a listing doc or a listing name/dict."""
	rows = listing.get("price_tiers") if isinstance(listing, Document) else None
	if rows is None:
		rows = frappe.get_all(
			"HAT Listing Price Tier",
			filters={"parent": listing.name, "parenttype": "HAT Listing", "parentfield": "price_tiers"},
			fields=["from_qty", "price"],
		)
	return sorted((flt(row.from_qty), flt(row.price)) for row in rows)


def tier_price(tiers, qty):
	"""Price of the range `qty` falls in: the last range starting at or below it (whole quantity)."""
	price = None
	for from_qty, tier in tiers:
		if flt(qty) >= from_qty:
			price = tier
	return price if price is not None else (tiers[0][1] if tiers else None)


def get_tier_rates(listing, hotel, on_date=None):
	"""The ranges as the hotel sees them: public price and the hotel's price per range."""
	if listing.price_type != "Price on Quantity":
		return []
	own = get_listing_discount(listing, on_date)
	discount = max(get_partner_discount(listing, hotel, on_date), own["percentage"] if own else 0)
	tiers = [
		{"from_qty": from_qty, "price": price, "rate": price * (100 - discount) / 100}
		for from_qty, price in get_price_tiers(listing)
	]
	if partnerships_hidden():
		# Hotels see the price they pay, not a public price with a partner discount off it
		for tier in tiers:
			tier["price"] = tier["rate"]
	return tiers


def partnership_covers(partnership, item_group):
	"""A partnership without categories covers everything; otherwise the group or a parent must be listed."""
	categories = frappe.get_all(
		"HAT Category",
		filters={"parent": partnership, "parenttype": "HAT Partnership"},
		pluck="item_group",
	)
	if not categories:
		return True
	return bool({item_group, *get_ancestors_of("Item Group", item_group)} & set(categories))


def get_user_hotel(user=None):
	"""The hotel a hotel user belongs to, from their User Permission on Customer."""
	customers = frappe.get_all(
		"User Permission",
		filters={"user": user or frappe.session.user, "allow": "Customer"},
		pluck="for_value",
	)
	hotels = [c for c in customers if is_client(c)]
	return hotels[0] if len(hotels) == 1 else None


def resolve_hotel(hotel=None):
	"""The hotel to act for: the user's own, or — for HAT staff only — the one they name.

	Never trust a hotel passed from the client: prices, partner discounts and carts are private."""
	own = get_user_hotel()
	if not hotel or hotel == own:
		return own
	if not set(frappe.get_roles()) & STAFF_ROLES or not frappe.has_permission("Customer", "read", hotel):
		frappe.throw(_("You can only act for your own business"), frappe.PermissionError)
	if not is_client(hotel):
		frappe.throw(_("{0} is not a client").format(frappe.bold(hotel)))
	return hotel


@frappe.whitelist()
def get_price_for_hotel(listing: str, hotel: str | None = None) -> dict:
	doc = frappe.get_doc("HAT Listing", listing)
	doc.check_permission("read")
	hotel = resolve_hotel(hotel)
	rate = get_listing_rate(doc, hotel)
	return {
		"hotel": hotel,
		"rate": rate,
		# Hotels see the price they pay, not a public price with a partner discount off it
		"public_price": rate if partnerships_hidden() else doc.price,
		"price_type": doc.price_type,
		"tiers": get_tier_rates(doc, hotel),
		"discount": get_listing_discount(doc),
	}


@frappe.whitelist()
def get_distributors_for_region(hotel: str | None = None) -> list[str]:
	"""Distributors that list the hotel's territory in their coverage, or list no coverage at all."""
	hotel = resolve_hotel(hotel)
	territory = hotel and frappe.db.get_value("Customer", hotel, "territory")
	if not territory:
		frappe.throw(_("Set the client's Territory to filter by delivery region"))
	coverage = {}
	for row in frappe.get_all(
		"HAT Coverage Area", filters={"parenttype": "Supplier"}, fields=["parent", "territory"]
	):
		coverage.setdefault(row.parent, set()).add(row.territory)
	return [
		d
		for d in frappe.get_all("Supplier", filters={"supplier_group": "Distributor"}, pluck="name")
		if d not in coverage or territory in coverage[d]
	]


@frappe.whitelist(methods=["POST"])
def create_product(item_name: str, item_group: str, uom: str) -> str:
	"""Add a product to the HAT catalogue for a new listing, or return the one with the same name."""
	if not frappe.has_permission("HAT Listing", "create"):
		frappe.throw(_("Not permitted to create products"), frappe.PermissionError)
	item_name = item_name.strip()
	existing = frappe.db.get_value("Item", {"item_name": item_name, "disabled": 0})
	if existing:
		return existing
	if frappe.db.get_value("Item Group", item_group, "is_group"):
		frappe.throw(_("{0} is a category; choose one of its product groups").format(frappe.bold(item_group)))
	distributors = frappe.get_all(
		"User Permission", filters={"user": frappe.session.user, "allow": "Supplier"}, pluck="for_value"
	)
	return (
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": next_item_code(item_group),
				"item_name": item_name[:140],
				"description": item_name,
				"item_group": item_group,
				"stock_uom": uom,
				"is_stock_item": 0,
				"is_purchase_item": 1,
				"is_sales_item": 1,
				"include_item_in_manufacturing": 0,
				"supplier_items": [{"supplier": d} for d in distributors],
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def set_item_code(doc, method=None):
	"""Item before_insert: a new product without a code gets the next HAT-<category>-0001."""
	doc.item_code = (doc.item_code or "").strip()
	if not doc.item_code and not doc.variant_of and doc.item_group:
		doc.item_code = next_item_code(doc.item_group)


def next_item_code(item_group):
	"""HAT-<category code>-0001, numbered per top-level category."""
	groups = {item_group, *get_ancestors_of("Item Group", item_group)}
	code = next((code for category, code in CATEGORY_CODES.items() if category in groups), "GN")
	prefix = f"HAT-{code}-"
	numbers = [
		int(name.removeprefix(prefix))
		for name in frappe.get_all("Item", filters={"name": ("like", f"{prefix}%")}, pluck="name")
		if name.removeprefix(prefix).isdigit()
	]
	return f"{prefix}{max(numbers, default=0) + 1:04d}"


FACT_FIELDS = [
	"product_kind",
	"pieces_per_unit",
	"country_of_origin",
	"barcode",
	"storage",
	"shelf_life_days",
	"no_allergens",
	"data_sheet",
	"safety_data_sheet",
]
OFFER_FIELDS = [
	"name",
	"item",
	"item_name",
	"title",
	"brand",
	"image",
	"item_group",
	"distributor",
	"distributor_name",
	"distributor_rating",
	"price_type",
	"price",
	"uom",
	"minimum_qty",
	"lead_time_days",
	"availability",
	"completeness",
	*FACT_FIELDS,
	*DISCOUNT_FIELDS,
]


@frappe.whitelist()
def get_marketplace(
	search: str | None = None,
	item_group: str | None = None,
	hotel: str | None = None,
	in_my_region: bool = False,
	available_only: bool = False,
	start: int = 0,
	page_length: int = 24,
	distributor: str | None = None,
	dietary_tag: str | None = None,
	free_from: str | None = None,
	sort_by: str | None = None,
	sort_order: str | None = None,
	filters: str | list | None = None,
) -> dict:
	"""Listings on the marketplace, one card each, most complete first (docs/specs/listing-facts-insights.md).

	`sort_by` is one of MARKETPLACE_SORTS (anything else: most complete), `sort_order` asc or desc.

	`search` matches the listing (title, code, brand) or its item (name, code). Each listing comes
	priced for the hotel, with `item_name` and `other_offers`: how many other listings of the same
	item the user may see. `dietary_tag` keeps listings with that tag; `free_from` keeps listings
	that declare their allergens and contain no trace of that one. `filters` are the page's Filter
	button conditions, as on the HAT Listing list."""
	hotel = resolve_hotel(hotel)
	extra_filters = listing_filters(filters)
	filters = [["published", "=", 1], *extra_filters]
	if distributor:
		filters.append(["distributor", "=", distributor])
	if item_group:
		filters.append(["item_group", "descendants of (inclusive)", item_group])
	if frappe.utils.sbool(available_only):
		filters.append(["availability", "=", "Available"])
	if frappe.utils.sbool(in_my_region):
		filters.append(["distributor", "in", get_distributors_for_region(hotel) or [""]])
	if dietary_tag:
		filters.append(
			["name", "in", child_parents("HAT Listing Dietary Tag", "dietary_tag", dietary_tag) or [""]]
		)
	if free_from:
		filters.append(["name", "in", get_free_from(free_from) or [""]])
	or_filters = None
	if search:
		or_filters = [
			[field, "like", f"%{search}%"] for field in ("title", "name", "brand", "item_name", "item")
		]

	page_length = frappe.utils.cint(page_length)
	names = frappe.get_list(
		"HAT Listing",
		filters=filters,
		or_filters=or_filters,
		pluck="name",
		order_by=marketplace_order_by(sort_by, sort_order),
		# a condition on a table (e.g. allergens) joins it: one row per listing all the same
		distinct=any(f[0] != "HAT Listing" for f in extra_filters),
		start=frappe.utils.cint(start),
		page_length=page_length + 1,
	)
	has_more = len(names) > page_length
	names = names[:page_length]
	if not names:
		return {"hotel": hotel, "listings": [], "has_more": False}

	items = set(frappe.get_all("HAT Listing", filters={"name": ("in", names)}, pluck="item"))
	# Every published listing of these items, so the card knows its competitors and the best price
	offers = get_offers(list(items), [["published", "=", 1]], hotel)
	by_name = {o.name: o for item_offers in offers.values() for o in item_offers}
	listings = []
	for name in names:
		offer = by_name.get(name)
		if not offer:
			continue
		offer.other_offers = len(offers[offer.item]) - 1
		listings.append(offer)
	return {"hotel": hotel, "listings": listings, "has_more": has_more}


def listing_filters(filters):
	"""The Filter button's conditions: [doctype, field, operator, value] on HAT Listing or one of its
	tables, as the HAT Listing list sends them. frappe.get_list then checks fields and permissions
	exactly as for that list."""
	if not filters:
		return []
	if isinstance(filters, str):
		filters = frappe.parse_json(filters)
	allowed = {"HAT Listing", *(df.options for df in frappe.get_meta("HAT Listing").get_table_fields())}
	result = []
	for f in filters or []:
		if not isinstance(f, list | tuple) or len(f) < 4 or f[0] not in allowed:
			frappe.throw(_("Filters can only be on listings"), frappe.ValidationError)
		result.append(list(f[:4]))
	return result


# The marketplace's sort options (the page's sort selector). Price isn't one: hotels see partner
# prices, which the query doesn't know.
MARKETPLACE_SORTS = ("completeness", "creation", "title")


def marketplace_order_by(sort_by=None, sort_order=None):
	"""A safe ORDER BY from the client's choice; ties keep the default order."""
	field = sort_by if sort_by in MARKETPLACE_SORTS else "completeness"
	order = "asc" if sort_order == "asc" else "desc"
	return f"`tabHAT Listing`.`{field}` {order}, `tabHAT Listing`.`title` asc, `tabHAT Listing`.`name` asc"


def child_parents(child_doctype, field, value, parentfield=None):
	"""Listings with a child row of that value."""
	filters = {"parenttype": "HAT Listing", field: value}
	if parentfield:
		filters["parentfield"] = parentfield
	return list(set(frappe.get_all(child_doctype, filters=filters, pluck="parent")))


def get_free_from(allergen):
	"""Listings that declare their allergens (rows, or none of the 14) and have no trace of this one."""
	declared = set(frappe.get_all("HAT Listing", filters={"no_allergens": 1}, pluck="name"))
	declared |= set(child_parents("HAT Listing Allergen", "parentfield", "allergens"))
	return list(declared - set(child_parents("HAT Listing Allergen", "allergen", allergen)))


def get_offers(codes, filters, hotel, or_filters=None):
	"""The offers the user may see for these products, priced for the hotel: {item: [offer, ...]}.

	Each product's offers come available first, then cheapest; `best_price` marks the cheapest
	fixed price when several distributors compete."""
	offers = {}
	for offer in frappe.get_list(
		"HAT Listing",
		filters=[*filters, ["item", "in", codes]],
		or_filters=or_filters,
		fields=OFFER_FIELDS,
		limit_page_length=0,
	):
		offer.rate = get_listing_rate(offer, hotel)
		offer.tiers = get_tier_rates(offer, hotel)
		offer.discount = get_listing_discount(offer)
		for field in DISCOUNT_FIELDS:
			offer.pop(field, None)
		if partnerships_hidden() and offer.rate is not None:
			offer.price = offer.rate
		offers.setdefault(offer.item, []).append(offer)
	add_listing_details([o for product_offers in offers.values() for o in product_offers])
	for product_offers in offers.values():
		product_offers.sort(key=lambda o: (o.availability != "Available", o.rate is None, o.rate or 0))
		fixed = [o.rate for o in product_offers if o.availability == "Available" and o.rate is not None]
		for offer in product_offers:
			offer.best_price = len(fixed) > 1 and offer.rate == min(fixed)
	return offers


def add_listing_details(offers):
	"""Each offer's variant attributes, extra pictures, valid certificates, allergens and dietary tags."""
	names = [o.name for o in offers]
	attributes = get_listing_rows("HAT Listing Attribute", names, ["parent", "attribute", "attribute_value"])
	gallery = get_listing_rows("HAT Listing Image", names, ["parent", "image", "caption"])
	certifications = get_valid_certifications(names)
	allergens = get_listing_rows("HAT Listing Allergen", names, ["parent", "parentfield", "allergen"])
	dietary = get_listing_rows("HAT Listing Dietary Tag", names, ["parent", "dietary_tag"])
	for offer in offers:
		rows = allergens.get(offer.name, [])
		offer.allergens = [r.allergen for r in rows if r.parentfield == "allergens"]
		offer.may_contain = [r.allergen for r in rows if r.parentfield == "may_contain"]
		offer.dietary_tags = [r.dietary_tag for r in dietary.get(offer.name, [])]
		offer.attributes = [
			{"attribute": r.attribute, "value": r.attribute_value} for r in attributes.get(offer.name, [])
		]
		offer.gallery = [{"image": r.image, "caption": r.caption} for r in gallery.get(offer.name, [])]
		offer.certifications = certifications.get(offer.name, [])


RELATED_PRODUCTS = 6


@frappe.whitelist()
def get_product(item: str, hotel: str | None = None) -> dict:
	"""The hotel's two read-only pages on /desk/hat-product/<code> (docs/specs/hotel-navigation.md).

	- A listing code opens the **listing profile**: the listing, the other listings of its item to
	  compare, their distributors, and more listings of the same category.
	- An item code opens the **product profile** (`listing` is None): the item with all its offers.
	- A listing the user can't see opens its item's product profile with `unavailable` set.

	Only published listings the user may see are shown, so the page never reveals one that is not
	on the marketplace."""
	hotel = resolve_hotel(hotel)
	filters = [["published", "=", 1]]
	listing = item if frappe.db.exists("HAT Listing", item) else None
	code = frappe.db.get_value("HAT Listing", listing, "item") if listing else item
	offers = get_offers([code], filters, hotel).get(code) if code else None
	main = next((o for o in offers or [] if o.name == listing), None) if listing else None
	unavailable = bool(listing and not main)
	if not offers:
		frappe.throw(_("This product is not on the marketplace"), frappe.DoesNotExistError)

	product = frappe.get_all(
		"Item",
		filters={"name": code},
		fields=["name", "item_name", "item_group", "image", "description", "stock_uom"],
	)[0]
	# Descriptions are Text Editor fields; clean them before the page renders them as HTML.
	product.description = sanitize_html(product.description or "")
	add_descriptions(offers)
	return {
		"hotel": hotel,
		"listing": main,
		"unavailable": unavailable,
		"product": product,
		"offers": offers,
		"distributors": get_distributor_cards([o.distributor for o in offers], hotel),
		"related": get_related_listings(main or offers[0], filters, hotel),
	}


@frappe.whitelist()
def get_listing_profile(listing: str, hotel: str | None = None) -> dict:
	"""One listing as a hotel sees it (the Profile tab): the offer priced for the hotel, with its
	variant, pictures, discount and valid certificates, and its distributor's card.

	The listing is read with the user's permissions, so hotels only get published listings of
	verified distributors; distributors and HAT staff also see unpublished ones (a preview)."""
	hotel = resolve_hotel(hotel)
	item = frappe.db.get_value("HAT Listing", listing, "item")
	offers = (get_offers([item], [["name", "=", listing]], hotel).get(item) if item else None) or []
	if not offers:
		frappe.throw(_("This listing is not on the marketplace"), frappe.DoesNotExistError)
	add_descriptions(offers)
	cards = get_distributor_cards([offers[0].distributor], hotel)
	return {"hotel": hotel, "offer": offers[0], "distributor": cards[0] if cards else None}


def add_descriptions(offers):
	"""Each offer's own description (a Text Editor field), cleaned to be shown as HTML."""
	descriptions = dict(
		frappe.get_all(
			"HAT Listing",
			filters={"name": ("in", [o.name for o in offers])},
			fields=["name", "description"],
			as_list=True,
		)
	)
	for offer in offers:
		offer.description = sanitize_html(descriptions.get(offer.name) or "")


def get_distributor_cards(distributors, hotel):
	"""What a hotel wants to know about each distributor before ordering."""
	names = list(dict.fromkeys(distributors))
	territory = hotel and frappe.db.get_value("Customer", hotel, "territory")
	coverage = {}
	for row in frappe.get_all(
		"HAT Coverage Area",
		filters={"parenttype": "Supplier", "parent": ("in", names)},
		fields=["parent", "territory"],
		order_by="idx asc",
	):
		coverage.setdefault(row.parent, []).append(row.territory)
	suppliers = {
		s.name: s
		for s in frappe.get_all(
			"Supplier",
			filters={"name": ("in", names)},
			fields=[
				"name",
				"supplier_name",
				"hat_verified",
				"hat_average_rating",
				"hat_minimum_order",
				"email_id",
				"mobile_no",
				"website",
			],
		)
	}
	cards = []
	for name in names:
		card = suppliers[name]
		card.coverage = coverage.get(name, [])
		# No coverage listed means the distributor delivers everywhere, as in the region filter.
		card.delivers_to_hotel = (not card.coverage or territory in card.coverage) if territory else None
		cards.append(card)
	return cards


def get_related_listings(listing, filters, hotel):
	"""Other items' listings in the same category, most complete first, priced for the hotel."""
	names = frappe.get_list(
		"HAT Listing",
		filters=[*filters, ["item_group", "=", listing.item_group], ["item", "!=", listing.item]],
		pluck="name",
		order_by="completeness desc, title asc",
		page_length=RELATED_PRODUCTS,
	)
	if not names:
		return []
	rows = frappe.get_list("HAT Listing", filters=[["name", "in", names]], fields=OFFER_FIELDS)
	order = {name: i for i, name in enumerate(names)}
	related = []
	for row in sorted(rows, key=lambda r: order[r.name]):
		tiers = get_tier_rates(row, hotel)
		rate = get_listing_rate(row, hotel)
		rates = [t["rate"] for t in tiers] if tiers else ([rate] if rate is not None else [])
		related.append(
			{
				"name": row.name,
				"title": row.title,
				"image": row.image,
				"distributor_name": row.distributor_name,
				"lowest_rate": min(rates) if rates and row.availability == "Available" else None,
			}
		)
	return related


@frappe.whitelist(methods=["POST"])
def add_to_order(listing: str, qty: float, hotel: str | None = None) -> str:
	"""Add a listing to the hotel's draft order request with its distributor, creating it if needed."""
	doc = frappe.get_doc("HAT Listing", listing)
	doc.check_permission("read")
	if not doc.published:
		frappe.throw(_("{0} is not published").format(frappe.bold(doc.title)))
	if doc.availability != "Available":
		frappe.throw(_("{0} is out of stock").format(frappe.bold(doc.title)))
	hotel = resolve_hotel(hotel)
	if not hotel:
		frappe.throw(_("Select the client you are ordering for"))
	check_serves(doc.distributor, hotel)
	check_can_sell(doc.distributor)

	draft = frappe.get_list(
		"HAT Order Request",
		filters={"hotel": hotel, "distributor": doc.distributor, "status": "Draft"},
		pluck="name",
		order_by="creation desc",
		limit=1,
	)
	if draft:
		order = frappe.get_doc("HAT Order Request", draft[0])
	else:
		order = frappe.new_doc("HAT Order Request")
		order.update({"hotel": hotel, "distributor": doc.distributor})

	order.append(
		"items",
		{
			"listing": doc.name,
			"item_group": doc.item_group,
			"item": doc.item,
			"description": doc.title,
			"qty": flt(qty),
			"uom": doc.uom,
			"rate": get_listing_rate(doc, hotel, order.transaction_date, flt(qty)),
		},
	)
	order.save()
	return order.name


def is_hotel_only(user):
	roles = set(frappe.get_roles(user))
	return "Hotel" in roles and not roles & STAFF_ROLES


def get_permission_query_conditions(user=None):
	"""Clients only see published listings of verified distributors that serve their sector
	(docs/specs/clients.md)."""
	user = user or frappe.session.user
	if not is_hotel_only(user):
		return ""
	sector = client_sector(get_user_hotel(user))
	return (
		"`tabHAT Listing`.published = 1 and "
		+ selling_condition("`tabHAT Listing`.distributor")
		+ " and "
		+ serving_condition("`tabHAT Listing`.distributor", sector)
	)


def has_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if not is_hotel_only(user):
		return True
	return bool(
		doc.published
		and can_sell(doc.distributor)
		and serves(doc.distributor, client_sector(get_user_hotel(user)))
	)


def get_product_kind(item_group):
	"""Food or Chemical, from the nearest category (itself first) that sets HAT Product Kind."""
	if not item_group:
		return None
	for group in (item_group, *get_ancestors_of("Item Group", item_group, order_by="lft desc")):
		kind = frappe.db.get_value("Item Group", group, "hat_product_kind")
		if kind:
			return kind
	return None


@frappe.whitelist()
def get_product_kind_of(item_group: str) -> str | None:
	"""The form asks while a listing is new, so the Food or Chemical fields show at once."""
	return get_product_kind(item_group)


def is_valid_gtin(code):
	"""EAN-8, UPC-A (12), EAN-13 and GTIN-14: digits with a correct GS1 check digit."""
	if not code.isdigit() or len(code) not in (8, 12, 13, 14):
		return False
	digits = [int(c) for c in code]
	total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
	return (10 - total % 10) % 10 == digits[-1]


def get_completeness(doc):
	"""How complete a listing is for hotels: {"score": percent, "checks": [{"label", "done"}]}."""
	kind = doc.product_kind or get_product_kind(doc.item_group)
	text = frappe.utils.strip_html(doc.description or "").strip()
	checks = [
		(_("Main picture"), bool(doc.image)),
		(_("At least one gallery picture"), bool(doc.get("gallery"))),
		(
			_("Description of {0} characters or more").format(MIN_DESCRIPTION_LENGTH),
			len(text) >= MIN_DESCRIPTION_LENGTH,
		),
		(_("Lead time"), cint(doc.lead_time_days) > 0),
		(_("Country of origin"), bool(doc.country_of_origin)),
		(_("Technical data sheet"), bool(doc.data_sheet)),
	]
	if kind in ("Food", "Chemical"):
		checks += [(_("Barcode"), bool(doc.barcode)), (_("Pieces per unit"), cint(doc.pieces_per_unit) > 0)]
	if kind == "Food":
		checks += [
			(_("Storage"), bool(doc.storage)),
			(_("Shelf life"), cint(doc.shelf_life_days) > 0),
			(_("Allergens declared"), bool(doc.no_allergens or doc.get("allergens"))),
		]
	if kind == "Chemical":
		checks.append((_("Safety data sheet"), bool(doc.safety_data_sheet)))
	done = sum(1 for _label, ok in checks if ok)
	return {
		"score": round(100 * done / len(checks)),
		"checks": [{"label": label, "done": ok} for label, ok in checks],
	}


@frappe.whitelist(methods=["POST"])
def record_listing_view(listing: str) -> None:
	"""A hotel user opened the listing page: one row per listing, user and day, counting views.
	Only hotels are counted, so distributors and Hatix looking at a listing don't inflate it."""
	user = frappe.session.user
	if not is_hotel_only(user):
		return
	doc = frappe.get_doc("HAT Listing", listing)
	doc.check_permission("read")
	key = {"listing": listing, "user": user, "view_date": today()}
	name = frappe.db.get_value("HAT Listing View", key)
	if name:
		frappe.db.set_value(
			"HAT Listing View",
			name,
			"views",
			cint(frappe.db.get_value("HAT Listing View", name, "views")) + 1,
			update_modified=False,
		)
		return
	frappe.get_doc({"doctype": "HAT Listing View", **key, "hotel": get_user_hotel(), "views": 1}).insert(
		ignore_permissions=True
	)


@frappe.whitelist()
def get_listing_insights(listing: str) -> dict:
	"""The last 30 days of a listing, for its distributor and Hatix: counts only, no hotel names."""
	if is_hotel_only(frappe.session.user):
		frappe.throw(_("Insights are for the distributor"), frappe.PermissionError)
	doc = frappe.get_doc("HAT Listing", listing)
	doc.check_permission("read")
	since = frappe.utils.add_days(today(), -INSIGHT_DAYS + 1)

	view = frappe.qb.DocType("HAT Listing View")
	views, hotels = (
		frappe.qb.from_(view)
		.select(Sum(view.views), frappe.query_builder.functions.Count(view.hotel).distinct())
		.where((view.listing == listing) & (view.view_date >= since))
	).run()[0]

	order = frappe.qb.DocType("HAT Order Request")
	line = frappe.qb.DocType("HAT Order Request Item")
	rows = (
		frappe.qb.from_(line)
		.join(order)
		.on(order.name == line.parent)
		.select(order.name, order.status, line.qty)
		.where(
			(line.listing == listing) & (line.parenttype == "HAT Order Request") & (order.creation >= since)
		)
	).run(as_dict=True)
	carts = {r.name for r in rows}
	ordered = [r for r in rows if r.status in ORDERED_STATES]
	orders = {r.name for r in ordered}
	return {
		"days": INSIGHT_DAYS,
		"views": cint(views),
		"hotels": cint(hotels),
		"carts": len(carts),
		"orders": len(orders),
		"units": sum(flt(r.qty) for r in ordered),
		"conversion": round(100 * len(orders) / hotels) if hotels else None,
	}


def get_item_dashboard(data):
	"""Show the distributors' listings of a product on the Item form."""
	data.setdefault("non_standard_fieldnames", {})["HAT Listing"] = "item"
	data.setdefault("transactions", []).insert(0, {"label": _("Hatix Marketplace"), "items": ["HAT Listing"]})
	return data


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def verified_distributor_query(
	doctype: str, txt: str, searchfield: str, start: int, page_len: int, filters: dict | None = None
) -> list:
	"""Link search for verified distributors, the ones the marketplace shows.

	Hotels may not read Supplier.hat_verified (only HAT staff set it), so they cannot filter on it
	from the browser; whether a distributor is verified is public, so the filter is applied here."""
	if not frappe.has_permission("Supplier", "read"):
		return []
	txt = f"%{txt or ''}%"
	return frappe.get_all(
		"Supplier",
		filters={"supplier_group": "Distributor", "disabled": 0, **selling_filters()},
		or_filters=[["name", "like", txt], ["supplier_name", "like", txt]],
		fields=["name", "supplier_name"],
		order_by="supplier_name asc",
		limit_start=start,
		limit_page_length=page_len,
		as_list=True,
	)
