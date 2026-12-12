# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase

from hat.hospitality_and_tourism_academy.doctype.hat_listing import hat_listing as marketplace
from hat.tests.test_cart import make_distributor, make_file, make_hotel, make_listing, make_user

PREFIX = "_Test HAT Facts"
FOOD, CHEMICAL, OTHER = "Brumëra & Bukë", "Kimikate & Detergjente", "Mjete Pastrimi"
GOOD_EAN, BAD_EAN = "4006381333931", "4006381333932"


class TestListingFacts(IntegrationTestCase):
	"""Facts, documents, listing marketplace, insights and completeness (docs/specs/listing-facts-insights.md)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		from hat.install import set_product_kinds

		set_product_kinds()
		cls.distributor = make_distributor(f"{PREFIX} Distributor")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		slug = PREFIX.lower().replace(" ", ".")
		cls.chef = make_user(f"{slug}.chef@example.com", "Hotel", cls.hotel)
		cls.seller = make_user(f"{slug}.seller@example.com", "Distributor", cls.distributor)

	def setUp(self):
		super().setUp()
		frappe.db.savepoint("hat_facts_test")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="hat_facts_test")
		super().tearDown()

	def listing(self, name, group=FOOD, **values):
		doc = frappe.get_doc("HAT Listing", make_listing(self.distributor, f"{PREFIX} {name}", group, 100))
		doc.update({"published": 1, **values})
		doc.save(ignore_permissions=True)
		return doc

	def test_the_category_decides_food_or_chemical(self):
		bread = self.listing("Bread", storage="Frozen", allergens=[{"allergen": "Gluten"}])
		self.assertEqual((bread.product_kind, bread.storage), ("Food", "Frozen"))
		cleaner = self.listing("Cleaner", CHEMICAL, storage="Frozen", allergens=[{"allergen": "Milk"}])
		self.assertEqual(cleaner.product_kind, "Chemical")
		self.assertFalse(cleaner.storage or cleaner.allergens, "food facts are cleared on a chemical")
		broom = self.listing("Broom", OTHER, safety_data_sheet="/files/sds.pdf")
		self.assertFalse(broom.product_kind or broom.safety_data_sheet)

	def test_facts_are_checked(self):
		self.assertEqual(self.listing("Barcode", barcode="4006 3813 3393 1").barcode, GOOD_EAN)
		for values in (
			{"barcode": BAD_EAN},
			{"barcode": "12345"},
			{"allergens": [{"allergen": "Milk"}], "may_contain": [{"allergen": "Milk"}]},
			{"allergens": [{"allergen": "Milk"}], "no_allergens": 1},
			{"data_sheet": "/files/sheet.exe"},
		):
			with self.subTest(values=values), self.assertRaises(frappe.ValidationError):
				self.listing("Wrong", **values)

	def test_hotels_see_facts_and_documents(self):
		data_sheet = make_file(self, "croissant.pdf", is_private=1)
		doc = self.listing(
			"Croissant",
			pieces_per_unit=48,
			country_of_origin="Italy",
			barcode=GOOD_EAN,
			shelf_life_days=180,
			allergens=[{"allergen": "Gluten"}, {"allergen": "Milk"}],
			may_contain=[{"allergen": "Nuts"}],
			dietary_tags=[{"dietary_tag": "Vegetarian"}],
			data_sheet=data_sheet,
		)
		frappe.set_user(self.chef)
		offer = marketplace.get_listing_profile(doc.name)["offer"]
		self.assertEqual(
			(offer.pieces_per_unit, offer.country_of_origin, offer.barcode, offer.data_sheet),
			(48, "Italy", GOOD_EAN, data_sheet),
		)
		self.assertEqual((offer.allergens, offer.may_contain), (["Gluten", "Milk"], ["Nuts"]))
		self.assertEqual(offer.dietary_tags, ["Vegetarian"])

	def test_marketplace_shows_listings_and_filters_them(self):
		none = self.listing("Bun", no_allergens=1, dietary_tags=[{"dietary_tag": "Vegan"}])
		milk = self.listing("Brioche", allergens=[{"allergen": "Milk"}])
		self.listing("Loaf")  # allergens not declared
		traces = self.listing("Roll", allergens=[{"allergen": "Eggs"}], may_contain=[{"allergen": "Nuts"}])
		frappe.set_user(self.chef)

		def names(search=PREFIX, **kwargs):
			return {
				o.name
				for o in marketplace.get_marketplace(search=search, page_length=100, **kwargs)["listings"]
			}

		self.assertEqual(names(free_from="Milk"), {none.name, traces.name})
		self.assertEqual(names(free_from="Nuts"), {none.name, milk.name})
		self.assertEqual(names(dietary_tag="Vegan"), {none.name})
		self.assertEqual(names(search=milk.name), {milk.name}, "a listing code")

	def test_complete_listings_come_first(self):
		bare = self.listing("Plain")
		rich = self.listing(
			"Rich", country_of_origin="Italy", lead_time_days=2, storage="Chilled", shelf_life_days=10
		)
		self.assertGreater(rich.completeness, bare.completeness)
		checks = {c["label"]: c["done"] for c in marketplace.get_completeness(rich)["checks"]}
		self.assertTrue(checks["Storage"])
		self.assertFalse(checks["Barcode"])
		listings = marketplace.get_marketplace(search=PREFIX, page_length=100)["listings"]
		self.assertLess(
			[o.name for o in listings].index(rich.name), [o.name for o in listings].index(bare.name)
		)
		rich.barcode = GOOD_EAN
		rich.save(ignore_permissions=True)
		self.assertGreater(rich.completeness, 0)

	def test_marketplace_sort(self):
		apple, zucchini = self.listing("Apple"), self.listing("Zucchini")
		frappe.set_user(self.chef)

		def order(**kwargs):
			names = [
				o.name
				for o in marketplace.get_marketplace(search=PREFIX, page_length=100, **kwargs)["listings"]
			]
			return names.index(apple.name) < names.index(zucchini.name)

		self.assertTrue(order(sort_by="title", sort_order="asc"))
		self.assertFalse(order(sort_by="title", sort_order="desc"))
		self.assertFalse(order(sort_by="creation", sort_order="desc"), "newest first")
		# anything else falls back to most complete, never into the SQL
		self.assertEqual(
			marketplace.marketplace_order_by("price; drop table x", "sideways"),
			marketplace.marketplace_order_by(),
		)
		order(sort_by="name`; --", sort_order="asc")

	def test_marketplace_filter_button(self):
		bun = self.listing("Filter Bun", no_allergens=1, lead_time_days=2)
		milk = self.listing("Filter Brioche", allergens=[{"allergen": "Milk"}], lead_time_days=5)
		frappe.set_user(self.chef)

		def names(filters):
			return {
				o.name
				for o in marketplace.get_marketplace(
					search=f"{PREFIX} Filter", page_length=100, filters=frappe.as_json(filters)
				)["listings"]
			}

		self.assertEqual(names([["HAT Listing", "lead_time_days", "<", 3]]), {bun.name})
		# a condition on one of the listing's tables, once per listing
		self.assertEqual(names([["HAT Listing Allergen", "allergen", "=", "Milk"]]), {milk.name})
		with self.assertRaises(frappe.ValidationError):
			names([["Customer", "name", "like", "%"]])

	def test_views_and_orders_make_the_insights(self):
		doc = self.listing("Baguette")
		frappe.set_user(self.chef)
		marketplace.record_listing_view(doc.name)
		marketplace.record_listing_view(doc.name)
		with self.assertRaises(frappe.PermissionError):
			marketplace.get_listing_insights(doc.name)
		order = frappe.get_doc("HAT Order Request", marketplace.add_to_order(doc.name, 6, self.hotel))
		frappe.set_user(self.seller)
		marketplace.record_listing_view(doc.name)  # the distributor's own looks don't count
		self.assertEqual(
			{k: v for k, v in marketplace.get_listing_insights(doc.name).items() if k != "days"},
			{"views": 2, "hotels": 1, "carts": 1, "orders": 0, "units": 0, "conversion": 0},
		)
		frappe.set_user("Administrator")
		apply_workflow(order, "Send to Distributor")
		insights = marketplace.get_listing_insights(doc.name)
		self.assertEqual((insights["orders"], insights["units"], insights["conversion"]), (1, 6, 100))

	def test_listing_and_product_profiles(self):
		"""docs/specs/hotel-navigation.md: a listing code opens the listing profile, an item code the
		product profile with all its offers, and a hidden listing its product profile."""
		doc = self.listing("Ciabatta")
		other = frappe.get_doc("HAT Listing", make_listing(self.distributor, f"{PREFIX} Other", FOOD, 90))
		other.update(
			{
				"item": doc.item,
				"published": 1,
				"attribute_values": [{"attribute": "Weight", "attribute_value": "90 g"}],
			}
		)
		other.save(ignore_permissions=True)
		frappe.set_user(self.chef)
		page = marketplace.get_product(doc.name)
		self.assertEqual((page["listing"].name, page["unavailable"]), (doc.name, False))
		self.assertEqual(page["listing"].item_name, page["product"].item_name)
		product = marketplace.get_product(doc.item)
		self.assertIsNone(product["listing"])
		self.assertEqual({o.name for o in product["offers"]}, {doc.name, other.name})
		frappe.set_user("Administrator")
		doc.db_set("published", 0)
		frappe.set_user(self.chef)
		hidden = marketplace.get_product(doc.name)
		self.assertEqual((hidden["listing"], hidden["unavailable"]), (None, True))
		self.assertEqual([o.name for o in hidden["offers"]], [other.name])
		frappe.set_user("Administrator")
		other.db_set("published", 0)
		frappe.set_user(self.chef)
		with self.assertRaises(frappe.DoesNotExistError):
			marketplace.get_product(doc.name)
