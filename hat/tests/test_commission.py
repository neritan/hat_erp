# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.client import get as client_get
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from hat.commission import CATEGORY_RATE, DEFAULT_RATE, DISTRIBUTOR_RATE
from hat.hatix.doctype.hat_listing import hat_listing as marketplace
from hat.tests.test_cart import make_distributor, make_hotel, make_user

PREFIX = "_Test HAT Commission"
EMAIL = PREFIX.lower().replace(" ", ".")
FOOD = "Ushqim & Pije"
COFFEE = "Kafe"  # under Ushqim & Pije
EQUIPMENT = "Pajisje Kuzhine, Enë & Shërbim Restoranti"
FRIDGES = "Frigoriferë & Prodhues Akulli"  # under the equipment category


class TestCommission(IntegrationTestCase):
	"""Commission per category, agreed distributor rates and the order-amount reduction
	(docs/specs/commission.md)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.distributor = make_distributor(f"{PREFIX} Distributor")
		cls.other = make_distributor(f"{PREFIX} Other Distributor")
		cls.partner = make_distributor(f"{PREFIX} Partner Distributor")
		cls.coffee = marketplace.create_product(f"{PREFIX} Coffee", COFFEE, "Nos")
		cls.fridge = marketplace.create_product(f"{PREFIX} Fridge", FRIDGES, "Nos")
		cls.hotel_user = make_user(f"{EMAIL}.hotel@example.com", "Hotel", cls.hotel)
		cls.distributor_user = make_user(f"{EMAIL}.distributor@example.com", "Distributor", cls.distributor)

	def setUp(self):
		frappe.set_user("Administrator")
		self.settings(default=0, categories={}, reductions={})
		self.agree(self.distributor, {}, reductions={})

	def tearDown(self):
		frappe.set_user("Administrator")

	# helpers

	def settings(self, default=None, categories=None, reductions=None):
		doc = frappe.get_single("HAT Settings")
		if default is not None:
			doc.default_commission_rate = default
		if categories is not None:
			doc.set(
				"category_commissions",
				[{"item_group": g, "commission_rate": r} for g, r in categories.items()],
			)
		if reductions is not None:
			doc.set(
				"commission_reductions", [{"from_amount": a, "coefficient": c} for a, c in reductions.items()]
			)
		doc.save()

	def agree(self, distributor, rates, reductions=None):
		doc = frappe.get_doc("Supplier", distributor)
		doc.set("hat_commission_rates", [{"item_group": g, "commission_rate": r} for g, r in rates.items()])
		if reductions is not None:
			doc.set(
				"hat_commission_reductions",
				[{"from_amount": a, "coefficient": c} for a, c in reductions.items()],
			)
		doc.save()

	def order(self, lines, distributor=None, request_type="Order"):
		"""lines: [(item, qty, rate)]"""
		items = []
		for item, qty, rate in lines:
			group = frappe.db.get_value("Item", item, "item_group")
			items.append(
				{
					"item": item,
					"item_group": group,
					"description": item,
					"qty": qty,
					"rate": rate,
					"uom": "Nos",
				}
			)
		return frappe.get_doc(
			{
				"doctype": "HAT Order Request",
				"hotel": self.hotel,
				"distributor": distributor or self.distributor,
				"request_type": request_type,
				"transaction_date": today(),
				"items": items,
			}
		).insert(ignore_permissions=True)

	# rates

	def test_rate_is_inherited_from_the_parent_category(self):
		self.settings(categories={FOOD: 5})
		order = self.order([(self.coffee, 10, 1000)])
		line = order.items[0]
		self.assertEqual((line.commission_rate, line.commission_source), (5, CATEGORY_RATE))
		self.assertEqual(order.commission_amount, 500)

	def test_each_line_has_its_category_rate(self):
		self.settings(categories={FOOD: 5, EQUIPMENT: 12})
		order = self.order([(self.coffee, 10, 1000), (self.fridge, 1, 10000)])
		self.assertEqual([line.commission_amount for line in order.items], [500, 1200])
		self.assertEqual(order.commission_amount, 1700)

	def test_agreed_distributor_rate_wins_at_any_level(self):
		self.settings(categories={COFFEE: 6})
		self.agree(self.distributor, {FOOD: 4})
		order = self.order([(self.coffee, 10, 1000)])
		self.assertEqual(
			(order.items[0].commission_rate, order.items[0].commission_source), (4, DISTRIBUTOR_RATE)
		)
		self.assertEqual(order.commission_amount, 400)
		# another distributor gets the Hatix rate
		self.assertEqual(self.order([(self.coffee, 10, 1000)], distributor=self.other).commission_amount, 600)

	def test_default_rate_when_nothing_is_configured(self):
		self.settings(default=3)
		order = self.order([(self.coffee, 10, 1000)])
		self.assertEqual(order.items[0].commission_source, DEFAULT_RATE)
		self.assertEqual(order.commission_amount, 300)
		self.assertEqual(order.commission_type, "HAT Default")

	# reduction by order amount

	def test_reduction_for_large_orders(self):
		self.settings(categories={FOOD: 8}, reductions={100000: 0.09})
		large = self.order([(self.coffee, 120, 1000)])
		self.assertAlmostEqual(large.items[0].commission_rate, 7.28)
		self.assertEqual((large.commission_coefficient, large.commission_amount), (0.09, 8736))
		small = self.order([(self.coffee, 90, 1000)])
		self.assertEqual((small.commission_coefficient, small.commission_amount), (0, 7200))

	def test_highest_matching_reduction_row_applies(self):
		self.settings(categories={FOOD: 10}, reductions={200000: 0.2, 50000: 0.1})
		self.assertEqual(self.order([(self.coffee, 100, 1000)]).commission_coefficient, 0.1)
		self.assertEqual(self.order([(self.coffee, 250, 1000)]).commission_coefficient, 0.2)

	def test_reduction_also_applies_to_agreed_rates(self):
		self.settings(reductions={100000: 0.5})
		self.agree(self.distributor, {FOOD: 4})
		order = self.order([(self.coffee, 100, 1000)])
		self.assertEqual((order.items[0].commission_rate, order.commission_amount), (2, 2000))

	def test_distributor_reductions_replace_the_settings_ones(self):
		self.settings(categories={FOOD: 10}, reductions={50000: 0.1})
		self.agree(self.distributor, {}, reductions={80000: 0.25, 200000: 0.4})
		# 60,000: the settings would give 0.1, but the distributor's own rows start at 80,000
		self.assertEqual(self.order([(self.coffee, 60, 1000)]).commission_coefficient, 0)
		order = self.order([(self.coffee, 100, 1000)])
		self.assertEqual((order.commission_coefficient, order.commission_amount), (0.25, 7500))
		self.assertEqual(self.order([(self.coffee, 250, 1000)]).commission_coefficient, 0.4)
		# a distributor without its own rows keeps the settings ones
		self.assertEqual(
			self.order([(self.coffee, 60, 1000)], distributor=self.other).commission_coefficient, 0.1
		)

	# when the rates are fixed

	def test_order_rates_are_fixed_when_sent(self):
		self.settings(categories={FOOD: 5})
		order = self.order([(self.coffee, 10, 1000)])
		self.settings(categories={FOOD: 6})
		order.save()
		self.assertEqual(order.commission_amount, 600)  # a draft follows the settings
		order = apply_workflow(order, "Send to Distributor")
		self.settings(categories={FOOD: 9}, reductions={1: 0.5})
		order.reload()
		order.save()
		self.assertEqual((order.items[0].commission_rate, order.commission_amount), (6, 600))
		# HAT staff correct the quantity: the fixed rate applies to the new amount
		order.items[0].qty = 20
		order.save()
		self.assertEqual(order.commission_amount, 1200)

	def test_request_for_quotation_is_fixed_when_quoted(self):
		self.settings(categories={FOOD: 5})
		order = self.order([(self.coffee, 10, 0)], request_type="Request for Quotation")
		order = apply_workflow(order, "Send to Distributor")
		self.settings(categories={FOOD: 7})
		order.reload()
		order.items[0].rate = 1000
		order.save()
		self.assertEqual(order.commission_amount, 700)  # still open: follows the settings
		order = apply_workflow(order, "Send Quote")
		self.settings(categories={FOOD: 9})
		order.reload()
		order.save()
		self.assertEqual(order.commission_amount, 700)

	# partnership unchanged

	def test_active_partnership_still_wins(self):
		self.settings(categories={FOOD: 8})
		partnership = frappe.get_doc(
			{
				"doctype": "HAT Partnership",
				"distributor": self.partner,
				"hotel": self.hotel,
				"start_date": add_days(today(), -1),
				"commission_type": "Percentage",
				"commission_rate": 5,
			}
		).insert(ignore_permissions=True)
		partnership.db_set("status", "Active")
		order = self.order([(self.coffee, 9, 1000)], distributor=self.partner)
		self.assertEqual((order.partnership, order.commission_type), (partnership.name, "Percentage"))
		self.assertEqual(order.commission_amount, 450)
		self.assertFalse(order.items[0].commission_rate)
		self.assertFalse(order.items[0].commission_source)

	# validation

	def test_invalid_settings_are_refused(self):
		for categories, reductions in (
			({FOOD: 120}, {}),
			({}, {1000: 1}),
			({}, {1000: -0.1}),
		):
			with self.assertRaises(frappe.ValidationError):
				self.settings(categories=categories, reductions=reductions)
		doc = frappe.get_single("HAT Settings")
		doc.set("category_commissions", [{"item_group": FOOD, "commission_rate": 5}] * 2)
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_reductions_are_sorted(self):
		self.settings(reductions={200000: 0.2, 50000: 0.1})
		rows = frappe.get_single("HAT Settings").commission_reductions
		self.assertEqual([r.from_amount for r in rows], [50000, 200000])

	def test_distributor_rate_twice_is_refused(self):
		doc = frappe.get_doc("Supplier", self.distributor)
		doc.set("hat_commission_rates", [{"item_group": FOOD, "commission_rate": 5}] * 2)
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_invalid_distributor_reductions_are_refused(self):
		for reductions in ({1000: 1}, {-5: 0.1}):
			with self.assertRaises(frappe.ValidationError):
				self.agree(self.distributor, {}, reductions=reductions)
		doc = frappe.get_doc("Supplier", self.distributor)
		doc.set("hat_commission_reductions", [{"from_amount": 1000, "coefficient": 0.1}] * 2)
		self.assertRaises(frappe.ValidationError, doc.save)

	# who sees what

	def test_distributor_sees_its_commission_and_rates_read_only(self):
		self.settings(categories={FOOD: 5})
		self.agree(self.distributor, {FOOD: 4})
		order = self.order([(self.coffee, 10, 1000)])
		# distributors see an order once it is sent, never the client's cart (HAT-136)
		frappe.db.set_value("HAT Order Request", order.name, "status", "Sent")
		frappe.set_user(self.distributor_user)
		doc = frappe.get_doc("HAT Order Request", order.name)
		self.assertTrue(doc.has_permlevel_access_to("commission_amount"))
		self.assertTrue(doc.items[0].has_permlevel_access_to("commission_rate"))
		data = client_get("HAT Order Request", order.name)
		self.assertEqual((data["commission_amount"], data["items"][0]["commission_rate"]), (400, 4))
		supplier = frappe.get_doc("Supplier", self.distributor)
		self.assertTrue(supplier.has_permlevel_access_to("hat_commission_rates", permission_type="read"))
		self.assertFalse(supplier.has_permlevel_access_to("hat_commission_rates", permission_type="write"))
		self.assertTrue(supplier.has_permlevel_access_to("hat_commission_reductions", permission_type="read"))
		self.assertFalse(
			supplier.has_permlevel_access_to("hat_commission_reductions", permission_type="write")
		)
		# a change sent by the distributor is not saved
		supplier.hat_commission_rates[0].commission_rate = 1
		supplier.save()
		frappe.set_user("Administrator")
		self.assertEqual(
			frappe.db.get_value("HAT Category Commission", {"parent": self.distributor}, "commission_rate"), 4
		)

	def test_hotel_sees_no_commission(self):
		self.settings(categories={FOOD: 5})
		order = self.order([(self.coffee, 10, 1000)])
		frappe.set_user(self.hotel_user)
		data = client_get("HAT Order Request", order.name)
		for field in ("commission_amount", "commission_type", "commission_coefficient"):
			self.assertFalse(data.get(field), field)
		for field in ("commission_base_rate", "commission_source", "commission_rate", "commission_amount"):
			self.assertFalse(data["items"][0].get(field), field)
		supplier = frappe.get_doc("Supplier", self.distributor)
		for field in ("hat_commission_rates", "hat_commission_reductions"):
			self.assertFalse(supplier.has_permlevel_access_to(field), field)
