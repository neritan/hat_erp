# Copyright (c) 2026, HAT and Contributors
# See license.txt

"""Quotes with several variants of one requested product (HAT-94), compared and awarded per
variant (HAT-95). Spec: docs/specs/quote-requests.md."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from hat.hatix.doctype.hat_listing import hat_listing as marketplace
from hat.hatix.doctype.hat_quote.hat_quote import get_listing_offer, get_quote_lines
from hat.tests.test_cart import make_distributor, make_hotel

PREFIX = "_Test HAT QVar"
GROUP = "Tekstile Banjoje"


def make_variant(distributor, item, price, weight, minimum_qty=1, published=1):
	return (
		frappe.get_doc(
			{
				"doctype": "HAT Listing",
				"item": item,
				"distributor": distributor,
				"price": price,
				"minimum_qty": minimum_qty,
				"published": published,
				"attribute_values": [{"attribute": "Weight", "attribute_value": weight}],
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


class TestQuoteVariants(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.alpha = make_distributor(f"{PREFIX} Alpha")
		cls.beta = make_distributor(f"{PREFIX} Beta")
		cls.towel = marketplace.create_product(f"{PREFIX} Towel", GROUP, "Nos")
		cls.robe = marketplace.create_product(f"{PREFIX} Robe", GROUP, "Nos")
		cls.towel_500 = make_variant(cls.alpha, cls.towel, 1200, "500 g")
		cls.towel_400 = make_variant(cls.alpha, cls.towel, 900, "400 g")
		cls.towel_big = make_variant(cls.alpha, cls.towel, 1500, "700 g", minimum_qty=100)
		cls.robe_alpha = make_variant(cls.alpha, cls.robe, 3000, "1 kg")
		cls.towel_beta = make_variant(cls.beta, cls.towel, 1000, "450 g")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("hat_qvar_test")
		self.request = frappe.get_doc(
			{
				"doctype": "HAT Quote Request",
				"hotel": self.hotel,
				"title": f"{PREFIX} Request",
				"quote_deadline": add_days(today(), 7),
				"items": [
					{"item": self.towel, "item_group": GROUP, "description": "Towel", "qty": 20},
					{"item_group": GROUP, "description": "Any bath textile", "qty": 5},
				],
			}
		).insert(ignore_permissions=True)
		self.request.publish()
		self.towel_line, self.any_line = (row.name for row in self.request.items)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="hat_qvar_test")
		super().tearDown()

	def make_quote(self, distributor, extra=(), submit=True):
		quote = frappe.get_doc(
			{
				"doctype": "HAT Quote",
				"quote_request": self.request.name,
				"distributor": distributor,
				"items": get_quote_lines(self.request.name, distributor),
			}
		)
		for row in quote.items:
			row.rate = row.rate or 500
		for values in extra:
			quote.append("items", {"can_supply": 1, **values})
		quote.insert(ignore_permissions=True)
		if submit:
			quote.submit_quote()
		return quote

	# HAT-94: the distributor's quote

	def test_quote_starts_with_one_row_per_product_from_the_cheapest_listing(self):
		lines = get_quote_lines(self.request.name, self.alpha)
		self.assertEqual([line["request_item"] for line in lines], [self.towel_line, self.any_line])
		self.assertEqual(lines[0]["listing"], self.towel_400)
		self.assertEqual(lines[0]["rate"], 900)
		self.assertIn("400 g", lines[0]["variant"])
		self.assertIsNone(lines[1]["listing"])

	def test_extra_variants_are_kept_and_grouped_by_product(self):
		quote = self.make_quote(
			self.alpha,
			[
				{"request_item": self.towel_line, "listing": self.towel_500, "rate": 1150},
				{"request_item": self.any_line, "listing": self.robe_alpha, "rate": 2900},
				{"request_item": self.towel_line, "variant": "Generic 300 g", "rate": 600},
				{"request_item": "no-such-line", "variant": "Dropped", "rate": 1},
			],
			submit=False,
		)
		rows = [(row.request_item, row.variant) for row in quote.items]
		self.assertEqual([r[0] for r in rows], [self.towel_line] * 3 + [self.any_line] * 2)
		self.assertNotIn("Dropped", [r[1] for r in rows])
		# product, quantity and unit always come from the request
		self.assertTrue(all(row.qty == 20 for row in quote.items[:3]))
		self.assertTrue(all(row.item == self.towel for row in quote.items[:3]))
		# a listing names its variant
		listing_row = next(row for row in quote.items if row.listing == self.towel_500)
		self.assertEqual(listing_row.variant, frappe.db.get_value("HAT Listing", self.towel_500, "title"))
		self.assertEqual(quote.total_amount, 900 * 20 + 1150 * 20 + 600 * 20 + 500 * 5 + 2900 * 5)

	def test_rows_of_one_product_must_be_told_apart(self):
		with self.assertRaisesRegex(frappe.ValidationError, "more than one offer"):
			self.make_quote(self.alpha, [{"request_item": self.any_line, "rate": 100}], submit=False)
		with self.assertRaisesRegex(frappe.ValidationError, "offered twice"):
			self.make_quote(
				self.alpha,
				[{"request_item": self.towel_line, "listing": self.towel_400, "rate": 100}],
				submit=False,
			)
		with self.assertRaisesRegex(frappe.ValidationError, "offered twice"):
			self.make_quote(
				self.alpha,
				[
					{"request_item": self.any_line, "variant": "Robe XL", "rate": 100},
					{"request_item": self.any_line, "variant": "robe xl ", "rate": 90},
				],
				submit=False,
			)

	def test_a_listing_must_fit_the_distributor_and_product(self):
		cases = [
			(self.towel_line, self.towel_beta, "not a published listing"),  # another distributor's
			(self.towel_line, self.robe_alpha, "is not a"),  # another product
			(self.towel_line, self.towel_big, "minimum order"),  # needs 100, hotel asks 20
		]
		for line, listing, message in cases:
			with self.subTest(listing=listing), self.assertRaisesRegex(frappe.ValidationError, message):
				self.make_quote(
					self.alpha, [{"request_item": line, "listing": listing, "rate": 1}], submit=False
				)
		frappe.db.set_value("HAT Listing", self.towel_500, "published", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "not a published listing"):
			self.make_quote(
				self.alpha,
				[{"request_item": self.towel_line, "listing": self.towel_500, "rate": 1}],
				submit=False,
			)

	def test_listing_offer_gives_title_and_price(self):
		offer = get_listing_offer(self.towel_500, 20)
		self.assertEqual(offer["rate"], 1200)
		self.assertIn("500 g", offer["title"])

	# HAT-95: the hotel compares and awards one variant

	def test_comparison_shows_every_variant_cheapest_first(self):
		alpha = self.make_quote(
			self.alpha,
			[{"request_item": self.towel_line, "listing": self.towel_500, "rate": 1150}],
		)
		beta = self.make_quote(self.beta)
		data = self.request.get_comparison()
		offers = {q.name: q.offers for q in data["quotes"]}
		self.assertEqual([o.rate for o in offers[alpha.name][self.towel_line]], [900, 1150])
		self.assertEqual(len(offers[beta.name][self.towel_line]), 1)
		self.assertEqual(offers[beta.name][self.towel_line][0].listing, self.towel_beta)

	def test_award_sends_the_chosen_variant_at_the_quoted_price(self):
		alpha = self.make_quote(
			self.alpha,
			[{"request_item": self.towel_line, "listing": self.towel_500, "rate": 1150}],
		)
		self.make_quote(self.beta)
		chosen = next(row for row in alpha.items if row.listing == self.towel_500)
		orders = self.request.award({self.towel_line: chosen.name})
		self.assertEqual(len(orders), 1)

		line = frappe.get_doc("HAT Quote Request", self.request.name).items[0]
		self.assertEqual(
			(line.awarded_quote, line.awarded_listing, line.awarded_rate, line.awarded_quote_item),
			(alpha.name, self.towel_500, 1150, chosen.name),
		)
		order = frappe.get_doc("HAT Order Request", orders[0])
		self.assertEqual(order.distributor, self.alpha)
		self.assertEqual(order.request_type, "Order")
		self.assertEqual(len(order.items), 1)
		self.assertEqual(order.items[0].listing, self.towel_500)
		self.assertEqual(order.items[0].rate, 1150)  # quoted, not the listing's 1200
		self.assertIn("500 g", order.items[0].description)
		self.assertEqual(frappe.db.get_value("HAT Quote", alpha.name, "status"), "Awarded")

	def test_a_quote_name_awards_only_when_it_has_one_variant(self):
		alpha = self.make_quote(
			self.alpha,
			[{"request_item": self.towel_line, "listing": self.towel_500, "rate": 1150}],
		)
		beta = self.make_quote(self.beta)
		with self.assertRaisesRegex(frappe.ValidationError, "not a priced offer"):
			self.request.award({self.towel_line: alpha.name})
		orders = self.request.award({self.towel_line: beta.name})
		order = frappe.get_doc("HAT Order Request", orders[0])
		self.assertEqual((order.distributor, order.items[0].listing), (self.beta, self.towel_beta))
