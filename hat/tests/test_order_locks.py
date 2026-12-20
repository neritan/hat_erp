# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.model.workflow import apply_workflow
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, today

from hat import cart
from hat.hatix.doctype.hat_listing.hat_listing import add_to_order
from hat.tests.test_cart import make_distributor, make_hotel, make_listing, make_user

PREFIX = "_Test HAT Lock"
EMAIL = PREFIX.lower().replace(" ", ".")


class TestOrderLocks(IntegrationTestCase):
	"""Orders and partnerships change only as the workflow allows, also through the API (HAT-136)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.dist = make_distributor(f"{PREFIX} Distributor")
		dist = frappe.get_doc("Supplier", cls.dist)
		dist.set("hat_commission_rates", [{"item_group": "Birra", "commission_rate": 5}])
		dist.save(ignore_permissions=True)
		cls.wine = make_listing(cls.dist, f"{PREFIX} Wine", "Birra", 1000)
		cls.cheese = make_listing(cls.dist, f"{PREFIX} Cheese", "Birra", 1)
		frappe.db.set_value("HAT Listing", cls.cheese, {"price_type": "Price on Request", "price": 0})
		cls.hotel_user = make_user(f"{EMAIL}.hotel@example.com", "Hotel", cls.hotel)
		cls.dist_user = make_user(f"{EMAIL}.dist@example.com", "Distributor", cls.dist)
		cls.staff_user = make_user(f"{EMAIL}.staff@example.com", "HAT Staff")

	def tearDown(self):
		frappe.set_user("Administrator")

	def draft(self, listing=None, qty=4):
		frappe.set_user(self.hotel_user)
		return add_to_order(listing or self.wine, qty)

	def sent(self, listing=None):
		name = self.draft(listing)
		cart.place_order(orders=[name])
		return name

	def completed(self):
		name = self.sent()
		frappe.set_user(self.dist_user)
		for action in ("Accept Order", "Mark Delivered"):
			apply_workflow(frappe.get_doc("HAT Order Request", name), action)
		frappe.set_user(self.hotel_user)
		apply_workflow(frappe.get_doc("HAT Order Request", name), "Confirm Receipt")
		return name

	def change_qty(self, user, name, qty=1):
		frappe.set_user(user)
		doc = frappe.get_doc("HAT Order Request", name)
		doc.items[0].qty = qty
		doc.save(ignore_version=False)  # tests skip the history unless asked
		return doc

	def test_the_distributor_cannot_change_a_sent_order(self):
		name = self.sent()
		self.assertRaises(frappe.PermissionError, self.change_qty, self.dist_user, name)
		frappe.set_user(self.dist_user)
		doc = frappe.get_doc("HAT Order Request", name)
		doc.items[0].rate = 1
		self.assertRaises(frappe.PermissionError, doc.save)

	def test_the_distributor_prices_what_is_on_request(self):
		name = self.sent(self.cheese)
		frappe.set_user(self.dist_user)
		doc = frappe.get_doc("HAT Order Request", name)
		self.assertEqual(doc.request_type, "Request for Quotation")
		doc.items[0].rate = 250
		doc.save()
		apply_workflow(doc, "Send Quote")
		frappe.set_user(self.hotel_user)
		apply_workflow(frappe.get_doc("HAT Order Request", name), "Accept Quote")
		doc = frappe.get_doc("HAT Order Request", name)
		self.assertEqual(doc.status, "Accepted")
		self.assertEqual(flt(doc.total_amount), 1000)

	def test_a_completed_order_keeps_its_amounts_and_commission(self):
		name = self.completed()
		before = frappe.db.get_value("HAT Order Request", name, ["total_amount", "commission_amount"])
		self.assertGreater(flt(before[1]), 0)
		self.assertRaises(frappe.PermissionError, self.change_qty, self.dist_user, name, 0.01)
		self.assertRaises(frappe.PermissionError, self.change_qty, self.hotel_user, name, 0.01)
		self.assertEqual(
			frappe.db.get_value("HAT Order Request", name, ["total_amount", "commission_amount"]), before
		)

	def test_staff_correct_an_order_and_its_history_shows_it(self):
		name = self.completed()
		doc = self.change_qty(self.staff_user, name, 3)
		self.assertEqual(flt(doc.total_amount), 3000)
		self.assertTrue(frappe.db.exists("Version", {"ref_doctype": "HAT Order Request", "docname": name}))

	def test_the_client_deletes_only_drafts(self):
		sent = self.sent()
		frappe.set_user(self.hotel_user)
		self.assertRaises(frappe.PermissionError, frappe.delete_doc, "HAT Order Request", sent)
		self.assertTrue(frappe.db.exists("HAT Order Request", sent))
		draft = self.draft()
		frappe.delete_doc("HAT Order Request", draft)
		self.assertFalse(frappe.db.exists("HAT Order Request", draft))

	def test_the_distributor_does_not_see_the_cart(self):
		name = self.draft()
		frappe.set_user(self.dist_user)
		self.assertFalse(frappe.has_permission("HAT Order Request", "read", name))
		self.assertNotIn(name, frappe.get_list("HAT Order Request", pluck="name"))
		frappe.set_user(self.hotel_user)
		cart.place_order(orders=[name])
		frappe.set_user(self.dist_user)
		self.assertTrue(frappe.has_permission("HAT Order Request", "read", name))
		self.assertIn(name, frappe.get_list("HAT Order Request", pluck="name"))

	def test_the_distributor_only_reads_its_partnership(self):
		partnership = frappe.get_doc(
			{
				"doctype": "HAT Partnership",
				"distributor": self.dist,
				"hotel": self.hotel,
				"start_date": today(),
				"commission_type": "Percentage",
				"commission_rate": 10,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self.dist_user)
		self.assertTrue(frappe.has_permission("HAT Partnership", "read", partnership.name))
		self.assertFalse(frappe.has_permission("HAT Partnership", "write", partnership.name))
		self.assertFalse(frappe.has_permission("HAT Partnership", "create"))
		doc = frappe.get_doc("HAT Partnership", partnership.name)
		doc.commission_type = "None"
		self.assertRaises(frappe.PermissionError, doc.save)
