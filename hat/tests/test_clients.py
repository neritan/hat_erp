# Copyright (c) 2026, HAT and Contributors
# See license.txt

"""Clients beyond hotels (HAT-133): sector and type, per-sector details, and distributors that
serve only some sectors. Spec: docs/specs/clients.md."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from hat.clients import ACCOMMODATION, RESTAURANT_BAR, client_groups, get_client_options, is_client
from hat.hatix.doctype.hat_listing import hat_listing as marketplace
from hat.hatix.doctype.hat_quote_request.hat_quote_request import distributor_query
from hat.tests.test_cart import make_distributor, make_hotel, make_listing, make_user

PREFIX = "_Test HAT Clients"
EMAIL = PREFIX.lower().replace(" ", ".")
GROUP = "Ushqime të Thata & Salca"


def set_sectors(distributor, *sectors):
	supplier = frappe.get_doc("Supplier", distributor)
	supplier.set("hat_sectors_served", [{"sector": s} for s in sectors])
	supplier.save(ignore_permissions=True)


def make_client(name, sector, client_type=None):
	make_hotel(name)
	client = frappe.get_doc("Customer", name)
	client.update({"hat_client_sector": sector, "hat_hotel_type": client_type})
	client.save(ignore_permissions=True)
	return name


class TestClients(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_client(f"{PREFIX} Hotel", ACCOMMODATION, "Resort")
		cls.restaurant = make_client(f"{PREFIX} Restaurant", RESTAURANT_BAR, "Restaurant")
		cls.everyone = make_distributor(f"{PREFIX} Everyone")
		cls.hotels_only = make_distributor(f"{PREFIX} Hotels Only")
		set_sectors(cls.everyone)
		set_sectors(cls.hotels_only, ACCOMMODATION)
		cls.open_listing = make_listing(cls.everyone, f"{PREFIX} Pasta", GROUP, 100)
		cls.hotel_listing = make_listing(cls.hotels_only, f"{PREFIX} Rice", GROUP, 100)
		cls.chef = make_user(f"{EMAIL}.chef@example.com", "Hotel", cls.restaurant)
		cls.manager = make_user(f"{EMAIL}.manager@example.com", "Hotel", cls.hotel)

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("hat_clients_test")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="hat_clients_test")
		super().tearDown()

	# Sector, type and details

	def test_sectors_and_types_exist(self):
		options = {o["sector"]: o for o in get_client_options()}
		self.assertEqual(list(options), [ACCOMMODATION, RESTAURANT_BAR, "Catering & Events", "Other"])
		self.assertIn("Café", options[RESTAURANT_BAR]["types"])
		self.assertTrue(options[ACCOMMODATION]["has_stars_rooms"])
		self.assertFalse(options[RESTAURANT_BAR]["has_stars_rooms"])

	def test_a_type_must_belong_to_the_sector(self):
		client = frappe.get_doc("Customer", self.restaurant)
		client.hat_hotel_type = "Resort"
		with self.assertRaisesRegex(frappe.ValidationError, "not a type of the sector"):
			client.save(ignore_permissions=True)

	def test_a_type_alone_sets_its_sector(self):
		client = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": f"{PREFIX} Café",
				"customer_group": "Hotel & Accommodation",
				"hat_hotel_type": "Café",
			}
		).insert(ignore_permissions=True)
		self.assertEqual((client.hat_client_sector, client.customer_group), (RESTAURANT_BAR, RESTAURANT_BAR))

	def test_a_client_without_sector_is_a_hotel(self):
		client = frappe.get_doc(
			{"doctype": "Customer", "customer_name": f"{PREFIX} Old", "customer_group": ACCOMMODATION}
		).insert(ignore_permissions=True)
		self.assertEqual(client.hat_client_sector, ACCOMMODATION)

	def test_the_customer_group_follows_the_sector(self):
		client = frappe.get_doc("Customer", self.hotel)
		self.assertEqual(client.customer_group, ACCOMMODATION)
		client.update({"hat_client_sector": RESTAURANT_BAR, "hat_hotel_type": "Bar"})
		client.save(ignore_permissions=True)
		self.assertEqual(client.customer_group, RESTAURANT_BAR)
		self.assertEqual(
			frappe.db.get_value("Customer Group", RESTAURANT_BAR, "parent_customer_group"), "Commercial"
		)

	def test_the_client_groups_are_the_sectors_under_commercial(self):
		self.assertEqual(set(client_groups()), {ACCOMMODATION, RESTAURANT_BAR, "Catering & Events", "Other"})
		for group in client_groups():
			self.assertEqual(
				frappe.db.get_value("Customer Group", group, "parent_customer_group"), "Commercial"
			)

	def test_a_customer_outside_the_client_groups_is_not_a_client(self):
		customer = frappe.get_doc(
			{"doctype": "Customer", "customer_name": f"{PREFIX} Person", "customer_group": "Individual"}
		).insert(ignore_permissions=True)
		self.assertFalse(customer.hat_client_sector)
		self.assertFalse(is_client(customer.name))
		with self.assertRaisesRegex(frappe.ValidationError, "is not a client"):
			frappe.get_doc(
				{
					"doctype": "HAT Order Request",
					"hotel": customer.name,
					"distributor": self.everyone,
					"items": [{"listing": self.open_listing, "qty": 1}],
				}
			).insert(ignore_permissions=True)

	def test_details_the_sector_lacks_are_cleared(self):
		client = frappe.get_doc("Customer", self.restaurant)
		client.update({"hat_star_rating": "4", "hat_number_of_rooms": 30, "hat_seats": 80})
		client.save(ignore_permissions=True)
		self.assertFalse(client.hat_star_rating)
		self.assertEqual(client.hat_number_of_rooms, 0)
		self.assertEqual(client.hat_seats, 80)

	# Marketplace

	def visible(self, user):
		frappe.set_user(user)
		try:
			return {
				row.name for row in marketplace.get_marketplace(search=PREFIX, page_length=50)["listings"]
			}
		finally:
			frappe.set_user("Administrator")

	def test_a_restaurant_does_not_see_distributors_serving_only_hotels(self):
		self.assertEqual(self.visible(self.chef), {self.open_listing})
		self.assertEqual(self.visible(self.manager), {self.open_listing, self.hotel_listing})

	def test_a_restaurant_can_not_order_from_them(self):
		frappe.set_user(self.chef)
		with self.assertRaises(frappe.PermissionError):
			marketplace.add_to_order(self.hotel_listing, 1)
		self.assertTrue(marketplace.add_to_order(self.open_listing, 1))

	def test_staff_ordering_for_a_restaurant_is_refused_too(self):
		with self.assertRaisesRegex(frappe.ValidationError, "does not serve"):
			marketplace.add_to_order(self.hotel_listing, 1, hotel=self.restaurant)

	def test_an_order_request_to_a_distributor_not_serving_the_sector_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "does not serve"):
			frappe.get_doc(
				{
					"doctype": "HAT Order Request",
					"hotel": self.restaurant,
					"distributor": self.hotels_only,
					"items": [{"listing": self.hotel_listing, "qty": 1}],
				}
			).insert(ignore_permissions=True)

	# Quote requests

	def make_request(self, client, **values):
		return frappe.get_doc(
			{
				"doctype": "HAT Quote Request",
				"hotel": client,
				"title": f"{PREFIX} Request",
				"quote_deadline": add_days(today(), 7),
				"items": [{"item_group": GROUP, "description": "Rice", "qty": 10, "uom": "Nos"}],
				**values,
			}
		).insert(ignore_permissions=True)

	def test_an_open_request_reaches_only_distributors_serving_the_sector(self):
		from hat.hatix.doctype.hat_quote_request.hat_quote_request import get_request_distributors

		restaurant = set(get_request_distributors(self.make_request(self.restaurant)))
		hotel = set(get_request_distributors(self.make_request(self.hotel)))
		self.assertIn(self.everyone, restaurant)
		self.assertNotIn(self.hotels_only, restaurant)
		self.assertTrue({self.everyone, self.hotels_only} <= hotel)

	def test_a_selected_request_can_not_invite_them(self):
		with self.assertRaisesRegex(frappe.ValidationError, "does not serve"):
			self.make_request(
				self.restaurant,
				audience="Selected",
				invited_distributors=[{"distributor": self.hotels_only}],
			)

	def test_the_distributor_search_offers_only_them(self):
		frappe.set_user(self.chef)
		names = {row[0] for row in distributor_query("Supplier", PREFIX, "name", 0, 20, {})}
		self.assertIn(self.everyone, names)
		self.assertNotIn(self.hotels_only, names)

	def test_requests_carry_the_client_sector_and_type(self):
		request = self.make_request(self.restaurant)
		self.assertEqual((request.client_sector, request.client_type), (RESTAURANT_BAR, "Restaurant"))

	# Joining

	def test_a_join_request_creates_a_client_with_its_sector(self):
		request = frappe.get_doc(
			{
				"doctype": "HAT Join Request",
				"join_as": "Client",
				"business_name": f"{PREFIX} Joined Bar",
				"nipt": "L99887766Q",
				"first_name": "Ana",
				"email": f"{EMAIL}.bar@example.com",
				"city": "Durrës",
				"hotel_type": "Bar",
				"seats": 40,
				"star_rating": "3",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(request.client_sector, RESTAURANT_BAR)
		self.assertFalse(request.star_rating)
		request.approve()
		client = frappe.get_doc("Customer", request.customer)
		self.assertEqual(
			(client.customer_group, client.hat_client_sector, client.hat_hotel_type, client.hat_seats),
			(RESTAURANT_BAR, RESTAURANT_BAR, "Bar", 40),
		)
		self.assertIn("Hotel", frappe.get_roles(request.user))
