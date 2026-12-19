# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import flt

from hat import cart
from hat.hatix.doctype.hat_listing.hat_listing import add_to_order
from hat.hatix.doctype.hat_order_request.hat_order_request import confirm_receipt
from hat.tests.test_cart import make_distributor, make_hotel, make_listing, make_user

PREFIX = "_Test HAT Receipt"
EMAIL = PREFIX.lower().replace(" ", ".")


class TestOrderReceipt(IntegrationTestCase):
	"""The client confirms what arrived; a short delivery is Delivered in Part (HAT-99)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.dist = make_distributor(f"{PREFIX} Distributor")
		# Its own commission rate, so the commission doesn't depend on the site's settings
		dist = frappe.get_doc("Supplier", cls.dist)
		dist.set("hat_commission_rates", [{"item_group": "Birra", "commission_rate": 5}])
		dist.save(ignore_permissions=True)
		cls.wine = make_listing(cls.dist, f"{PREFIX} Wine", "Birra", 1000)
		cls.beer = make_listing(cls.dist, f"{PREFIX} Beer", "Birra", 500)
		cls.hotel_user = make_user(f"{EMAIL}.hotel@example.com", "Hotel", cls.hotel)
		cls.dist_user = make_user(f"{EMAIL}.dist@example.com", "Distributor", cls.dist)

	def tearDown(self):
		frappe.set_user("Administrator")

	def delivered_order(self):
		"""4 wine and 2 beer, sent, accepted and delivered."""
		frappe.set_user(self.hotel_user)
		name = add_to_order(self.wine, 4)
		add_to_order(self.beer, 2)
		cart.place_order(orders=[name])
		frappe.set_user(self.dist_user)
		for action in ("Accept Order", "Mark Delivered"):
			apply_workflow(frappe.get_doc("HAT Order Request", name), action)
		frappe.set_user(self.hotel_user)
		return frappe.get_doc("HAT Order Request", name)

	def line(self, order, listing):
		return next(item for item in order.items if item.listing == listing)

	def test_everything_received(self):
		order = self.delivered_order()
		apply_workflow(order, "Confirm Receipt")
		order.reload()
		self.assertEqual(order.status, "Completed")
		self.assertFalse(order.delivered_in_part)
		self.assertEqual(flt(order.total_amount), 5000)
		self.assertEqual(flt(order.ordered_total), 5000)
		self.assertEqual([flt(i.received_qty) for i in order.items], [flt(i.qty) for i in order.items])

	def test_a_short_line_makes_it_delivered_in_part(self):
		order = self.delivered_order()
		full_commission = flt(order.commission_amount)
		wine = self.line(order, self.wine)
		confirm_receipt(
			order.name, [{"name": wine.name, "received_qty": 3, "receipt_note": "One bottle broken"}]
		)
		order.reload()
		wine = self.line(order, self.wine)
		self.assertEqual(order.status, "Completed")
		self.assertTrue(order.delivered_in_part)
		self.assertEqual((flt(wine.received_qty), flt(wine.amount)), (3, 3000))
		self.assertEqual(wine.receipt_note, "One bottle broken")
		self.assertEqual(flt(self.line(order, self.beer).received_qty), 2, "a line left out came in full")
		self.assertEqual(flt(order.ordered_total), 5000)
		self.assertEqual(flt(order.total_amount), 4000, "the total is on what was received")
		self.assertGreater(full_commission, 0)
		self.assertAlmostEqual(
			flt(order.commission_amount), full_commission * 4000 / 5000, 2, "and so is the commission"
		)

		# Saving it again later keeps the amounts on what was received
		frappe.set_user("Administrator")
		order.save()
		self.assertEqual(flt(order.total_amount), 4000)

	def test_the_distributor_hears_it_was_delivered_in_part(self):
		order = self.delivered_order()
		wine = self.line(order, self.wine)
		confirm_receipt(order.name, [{"name": wine.name, "received_qty": 1}])
		subjects = frappe.get_all(
			"Notification Log",
			filters={"for_user": self.dist_user, "document_name": order.name},
			pluck="subject",
			order_by="creation desc",
			limit=1,
		)
		self.assertIn("delivered in part", subjects[0])

	def test_received_must_be_between_zero_and_ordered(self):
		order = self.delivered_order()
		wine = self.line(order, self.wine)
		self.assertRaises(
			frappe.ValidationError, confirm_receipt, order.name, [{"name": wine.name, "received_qty": 5}]
		)
		lines = [{"name": item.name, "received_qty": 0} for item in order.items]
		self.assertRaises(frappe.ValidationError, confirm_receipt, order.name, lines)
		# Delivered in Part with nothing short: that is Confirm Receipt
		self.assertRaises(frappe.ValidationError, confirm_receipt, order.name)
		self.assertEqual(frappe.db.get_value("HAT Order Request", order.name, "status"), "Delivered")

	def test_only_the_client_confirms(self):
		order = self.delivered_order()
		wine = self.line(order, self.wine)
		frappe.set_user(self.dist_user)
		self.assertRaises(
			frappe.ValidationError, confirm_receipt, order.name, [{"name": wine.name, "received_qty": 1}]
		)
