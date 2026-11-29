# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from hat.hospitality_and_tourism_academy.doctype.hat_listing import hat_listing as marketplace
from hat.tests.test_cart import make_distributor, make_hotel, make_listing

PREFIX = "_Test HAT Disc"


class TestListingDiscount(IntegrationTestCase):
	"""A listing's own discount, ending on a date or after a number of units (docs/specs/listing-variants.md)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.other_hotel = make_hotel(f"{PREFIX} Other Hotel")
		cls.partner_hotel = make_hotel(f"{PREFIX} Partner Hotel")
		cls.distributor = make_distributor(f"{PREFIX} Distributor")
		cls.listing = make_listing(cls.distributor, f"{PREFIX} Coffee 1 kg", "Kafe", 1000)
		partnership = frappe.get_doc(
			{
				"doctype": "HAT Partnership",
				"distributor": cls.distributor,
				"hotel": cls.partner_hotel,
				"start_date": add_days(today(), -1),
				"discount_percentage": 20,
			}
		).insert(ignore_permissions=True)
		partnership.db_set("status", "Active")

	def setUp(self):
		super().setUp()
		frappe.db.savepoint("hat_discount_test")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="hat_discount_test")
		super().tearDown()

	def set_discount(self, percentage, until=None, units=0, start=None):
		doc = frappe.get_doc("HAT Listing", self.listing)
		doc.update(
			{
				"discount_percentage": percentage,
				"discount_until": until,
				"discount_units": units,
				"discount_from": start,
			}
		)
		doc.save(ignore_permissions=True)
		return doc

	def order(self, qty, hotel=None, send=True):
		order = frappe.get_doc(
			"HAT Order Request", marketplace.add_to_order(self.listing, qty, hotel or self.hotel)
		)
		if send:
			apply_workflow(order, "Send to Distributor")
			order.reload()
		return order

	def rate(self, hotel=None, qty=1):
		return marketplace.get_listing_rate(
			frappe.get_doc("HAT Listing", self.listing), hotel or self.hotel, qty=qty
		)

	def test_a_discount_needs_an_end(self):
		for kwargs in (
			{"percentage": 10},  # no end date, no units
			{"percentage": 100, "units": 5},
			{"percentage": 10, "until": add_days(today(), -2), "start": today()},  # ends before it starts
		):
			with self.subTest(**kwargs), self.assertRaises(frappe.ValidationError):
				self.set_discount(**kwargs)
		doc = self.set_discount(10, until=add_days(today(), 5))
		self.assertEqual(str(doc.discount_from), today(), "starts today when left empty")

	def test_discount_runs_until_its_end_date(self):
		self.set_discount(10, until=today())
		self.assertEqual(self.rate(), 900)
		self.set_discount(10, until=add_days(today(), -1), start=add_days(today(), -5))
		self.assertEqual(self.rate(), 1000)
		self.set_discount(10, until=add_days(today(), 9), start=add_days(today(), 1))
		self.assertEqual(self.rate(), 1000, "not started yet")

	def test_discount_ends_after_its_units(self):
		self.set_discount(10, units=10)
		first = self.order(6)
		self.assertEqual((first.items[0].rate, first.items[0].listing_discount), (900, 10))
		self.assertEqual(
			marketplace.get_listing_discount(frappe.get_doc("HAT Listing", self.listing))["units_left"], 4
		)

		too_many = self.order(5, hotel=self.other_hotel)
		self.assertEqual((too_many.items[0].rate, too_many.items[0].listing_discount), (1000, 0))
		fits = self.order(4)
		self.assertEqual(fits.items[0].rate, 900)
		self.assertIsNone(marketplace.get_listing_discount(frappe.get_doc("HAT Listing", self.listing)))
		self.assertEqual(self.rate(), 1000, "all discounted units are ordered")

	def test_drafts_do_not_use_up_units(self):
		self.set_discount(10, units=10)
		self.order(8, send=False)
		self.assertEqual(
			marketplace.get_listing_discount(frappe.get_doc("HAT Listing", self.listing))["units_left"], 10
		)

	def test_hotel_gets_the_better_of_partnership_and_discount(self):
		self.set_discount(15, until=add_days(today(), 5))
		self.assertEqual(self.rate(self.partner_hotel), 800, "the 20% partnership beats 15%")
		self.assertEqual(self.rate(self.hotel), 850)
		self.set_discount(25, until=add_days(today(), 5))
		self.assertEqual(self.rate(self.partner_hotel), 750)

	def test_partnership_lines_do_not_use_up_units(self):
		self.set_discount(15, units=10)
		order = self.order(8, hotel=self.partner_hotel)
		self.assertEqual((order.items[0].rate, order.items[0].listing_discount), (800, 0))
		self.assertEqual(
			marketplace.get_listing_discount(frappe.get_doc("HAT Listing", self.listing))["units_left"], 10
		)

	def test_sending_reprices_a_draft_whose_discount_ended(self):
		self.set_discount(10, until=add_days(today(), 3))
		order = self.order(2, send=False)
		self.assertEqual(order.items[0].rate, 900)
		frappe.db.set_value("HAT Listing", self.listing, "discount_until", add_days(today(), -1))
		frappe.db.set_value("HAT Listing", self.listing, "discount_from", add_days(today(), -5))
		apply_workflow(order, "Send to Distributor")
		order.reload()
		self.assertEqual((order.items[0].rate, order.items[0].listing_discount), (1000, 0))

	def test_price_on_request_has_no_discount(self):
		doc = frappe.get_doc("HAT Listing", self.listing)
		doc.update({"price_type": "Price on Request", "discount_percentage": 10, "discount_units": 5})
		doc.save(ignore_permissions=True)
		self.assertEqual(doc.discount_percentage, 0)
