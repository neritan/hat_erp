# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from hat.hospitality_and_tourism_academy.doctype.hat_listing import hat_listing as marketplace
from hat.tests.test_cart import make_distributor, make_file, make_hotel, make_user

PREFIX = "_Test HAT Var"
TYPE = f"{PREFIX} Type"
WEIGHT = f"{PREFIX} Weight"


class TestListingVariants(IntegrationTestCase):
	"""Listing variants, unit, gallery and certificates (docs/specs/listing-variants.md)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		make_attribute(TYPE)
		make_attribute(WEIGHT)
		cls.product = marketplace.create_product(f"{PREFIX} Brioche", "Birra", "Nos")
		cls.distributor = make_distributor(f"{PREFIX} Distributor")
		cls.other_distributor = make_distributor(f"{PREFIX} Other Distributor")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.seller = make_user(
			f"{PREFIX.lower().replace(' ', '.')}.seller@example.com", "Distributor", cls.distributor
		)
		cls.chef = make_user(f"{PREFIX.lower().replace(' ', '.')}.chef@example.com", "Hotel", cls.hotel)
		cls.certification = make_certification(f"{PREFIX} Organic")

	def setUp(self):
		super().setUp()
		frappe.db.savepoint("hat_variant_test")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="hat_variant_test")
		super().tearDown()

	def variant(self, values, distributor=None, **extra):
		return frappe.get_doc(
			{
				"doctype": "HAT Listing",
				"item": self.product,
				"distributor": distributor or self.distributor,
				"price": 100,
				"attribute_values": [{"attribute": a, "attribute_value": v} for a, v in values.items()],
				**extra,
			}
		).insert(ignore_permissions=True)

	def test_attributes_make_the_listing_a_variant(self):
		self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"}, distributor=self.other_distributor)
		doc = self.variant({WEIGHT: "92 G", TYPE: "Burger Bun Mini"})
		self.assertEqual(
			[(r.attribute, r.attribute_value) for r in doc.attribute_values],
			[(WEIGHT, "92 g"), (TYPE, "Burger Bun Mini")],
			"the distributor's order, with the spelling another listing already uses",
		)
		self.assertEqual(doc.title, f"{PREFIX} Brioche 92 g Burger Bun Mini")
		for values in (
			{TYPE: ""},  # no value
			{f"{PREFIX} Unknown": "x"},  # not an attribute
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				self.variant(values)
		with self.assertRaises(frappe.ValidationError):
			self.variant({}, attribute_values=[{"attribute": TYPE, "attribute_value": "A"}] * 2)

	def test_title_follows_the_values_unless_written(self):
		doc = self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"})
		doc.attribute_values[1].attribute_value = "55 g"
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.title, f"{PREFIX} Brioche Burger Plus 55 g")
		doc.title = "Brioche Burger Plus, box of 48"
		doc.save(ignore_permissions=True)
		doc.attribute_values[1].attribute_value = "92 g"
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.title, "Brioche Burger Plus, box of 48")

	def test_title_does_not_repeat_the_product(self):
		doc = self.variant({TYPE: f"{PREFIX} Brioche Loaf"})
		self.assertEqual(doc.title, f"{PREFIX} Brioche Loaf")

	def test_one_listing_per_distributor_and_variant(self):
		self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"})
		with self.assertRaises(frappe.ValidationError):
			self.variant({TYPE: "burger plus", WEIGHT: "92 g"})
		# Another variant, the product itself, and the same variant from another distributor are fine
		self.variant({TYPE: "Burger Bun Mini", WEIGHT: "55 g"})
		self.variant({})
		self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"}, distributor=self.other_distributor)
		with self.assertRaises(frappe.ValidationError):
			self.variant({})

	def test_brand_names_the_variant_and_tells_offers_apart(self):
		brand = make_brand(f"{PREFIX} Ronnefeldt")
		doc = self.variant({TYPE: "Burger Plus"}, brand=brand)
		self.assertEqual(doc.title, f"{brand} {PREFIX} Brioche Burger Plus")
		self.variant({TYPE: "Burger Plus"})  # same values, no brand: another variant
		with self.assertRaises(frappe.ValidationError):
			self.variant({TYPE: "burger plus"}, brand=brand)

	def test_listing_without_attributes_is_the_product(self):
		doc = self.variant({})
		self.assertEqual(doc.title, f"{PREFIX} Brioche")
		self.assertFalse(doc.attribute_values)

	def test_listing_unit_is_used_on_orders(self):
		doc = self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"}, uom="Box", published=1)
		self.assertEqual(doc.uom, "Box")
		order = frappe.get_doc("HAT Order Request", marketplace.add_to_order(doc.name, 3, self.hotel))
		self.assertEqual(order.items[-1].uom, "Box")
		self.assertEqual(order.items[-1].description, doc.title)

	def test_marketplace_search_finds_listing_names(self):
		plus = self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"}, published=1)
		mini = self.variant({TYPE: "Burger Bun Mini", WEIGHT: "55 g"}, published=1)

		def offers(search):
			listings = marketplace.get_marketplace(search=search, hotel=self.hotel)["listings"]
			return {o.name for o in listings if o.item == self.product}

		self.assertEqual(offers(f"{PREFIX} Brioche"), {plus.name, mini.name}, "the item: all its listings")
		self.assertEqual(offers("burger plus"), {plus.name}, "a listing title: that listing only")
		self.assertEqual(offers(mini.name), {mini.name}, "a listing code")
		self.assertEqual(offers("no such product"), set())

	def test_profile_shows_the_listing_as_hotels_see_it(self):
		doc = self.variant(
			{TYPE: "Burger Plus", WEIGHT: "92 g"},
			published=1,
			description="<p>Soft bun</p><script>alert(1)</script>",
			certifications=[{"certification": self.certification}],
		)
		frappe.set_user(self.chef)
		profile = marketplace.get_listing_profile(doc.name)
		offer = profile["offer"]
		self.assertEqual((profile["hotel"], offer.name, offer.title), (self.hotel, doc.name, doc.title))
		self.assertEqual(offer.rate, 100)
		self.assertEqual([a["value"] for a in offer.attributes], ["Burger Plus", "92 g"])
		self.assertEqual([c["certification"] for c in offer.certifications], [self.certification])
		self.assertIn("Soft bun", offer.description)
		self.assertNotIn("<script", offer.description)
		self.assertEqual(profile["distributor"]["name"], self.distributor)

		frappe.set_user("Administrator")
		doc.db_set("published", 0)
		frappe.set_user(self.chef)
		with self.assertRaises(frappe.DoesNotExistError):
			marketplace.get_listing_profile(doc.name)
		frappe.set_user(self.seller)
		self.assertEqual(
			marketplace.get_listing_profile(doc.name)["offer"].name, doc.name, "the distributor's preview"
		)

	def test_at_most_ten_more_pictures(self):
		pictures = [{"image": make_file(self, f"{PREFIX}-{i}.png")} for i in range(11)]
		with self.assertRaises(frappe.ValidationError):
			self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"}, gallery=pictures)
		doc = self.variant({TYPE: "Burger Plus", WEIGHT: "92 g"}, gallery=pictures[:10])
		self.assertEqual(len(doc.gallery), 10)

	def test_only_hatix_verifies_certificates(self):
		frappe.set_user(self.seller)
		doc = self.variant(
			{TYPE: "Burger Plus", WEIGHT: "92 g"},
			certifications=[{"certification": self.certification, "certificate_number": "A1", "verified": 1}],
		)
		self.assertEqual(doc.certifications[0].verified, 0, "a distributor can't verify")

		frappe.set_user("Administrator")
		doc.reload()
		doc.certifications[0].verified = 1
		doc.save()

		frappe.set_user(self.seller)
		doc.reload()
		doc.certifications[0].certificate_number = "A1"  # unchanged keeps the tick
		doc.save()
		self.assertEqual(doc.certifications[0].verified, 1)
		doc.certifications[0].certificate_number = "B2"
		doc.save()
		self.assertEqual(doc.certifications[0].verified, 0, "a changed certificate needs checking again")

	def test_hotels_see_only_valid_certificates(self):
		expired = make_certification(f"{PREFIX} Halal")
		doc = self.variant(
			{TYPE: "Burger Plus", WEIGHT: "92 g"},
			published=1,
			certifications=[
				{"certification": self.certification, "valid_until": add_days(today(), 30)},
				{"certification": expired, "valid_until": add_days(today(), -1)},
			],
		)
		frappe.set_user(self.chef)
		offer = next(o for o in marketplace.get_product(self.product)["offers"] if o.name == doc.name)
		self.assertEqual([c["certification"] for c in offer.certifications], [self.certification])
		self.assertEqual([a["value"] for a in offer.attributes], ["Burger Plus", "92 g"])


def make_attribute(name):
	if not frappe.db.exists("Item Attribute", name):
		frappe.get_doc({"doctype": "Item Attribute", "attribute_name": name}).insert(ignore_permissions=True)
	return name


def make_brand(name):
	if not frappe.db.exists("Brand", name):
		frappe.get_doc({"doctype": "Brand", "brand": name}).insert(ignore_permissions=True)
	return name


def make_certification(name):
	if not frappe.db.exists("HAT Certification", name):
		frappe.get_doc({"doctype": "HAT Certification", "certification_name": name}).insert(
			ignore_permissions=True
		)
	return name
