# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase

from hat import website
from hat.website.content import CONTENT

PREFIX = "_Test HAT Web"


def shape(value):
	"""The keys of a content block, recursively, without the text, to compare languages."""
	if isinstance(value, dict):
		return {key: shape(item) for key, item in value.items()}
	if isinstance(value, list):
		return [shape(item) for item in value]
	return None


class TestWebsite(IntegrationTestCase):
	"""The public website, join requests and contact messages (docs/specs/website.md)."""

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("hat_web_test")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback(save_point="hat_web_test")
		super().tearDown()

	def join(self, **overrides):
		frappe.set_user("Guest")
		data = {
			"join_as": "Client",
			"business_name": f"{PREFIX} Hotel",
			"client_sector": "Hotel & Accommodation",
			"nipt": "l 1234-5678 a",
			"first_name": "Ana",
			"last_name": "Test",
			"email": "ana.web.test@example.com",
			"accept_terms": "1",
			"city": "Tiranë",
			"star_rating": "4",
			"hotel_type": "Resort",
			"number_of_rooms": "80",
			"lang": "en",
		}
		data.update(overrides)
		result = website.join(**data)
		frappe.set_user("Administrator")
		return result

	def latest(self, doctype):
		return frappe.get_last_doc(doctype)

	def test_languages_have_the_same_text(self):
		self.assertEqual(shape(CONTENT["sq"]), shape(CONTENT["en"]))

	def test_pages_render_in_both_languages(self):
		from frappe.website.serve import get_response

		frappe.set_user("Guest")
		for lang in ("sq", "en"):
			for path in (
				"/",
				"hotels",
				"distributors",
				"about",
				"contact",
				"join",
				"terms",
				"privacy",
				"cookies",
			):
				frappe.local.form_dict = frappe._dict(_lang=lang)
				response = get_response(path)
				html = response.get_data(as_text=True)
				self.assertEqual(response.status_code, 200, f"{path} ({lang})")
				self.assertIn(f'<html lang="{lang}">', html, path)
				self.assertNotIn("{{", html, path)
				# The marketplace stays private: no prices on the website.
				self.assertNotIn("ALL", html.replace("ALLOW", ""), path)

	def test_join_request_reaches_staff(self):
		staff = "hat.web.staff@example.com"
		if not frappe.db.exists("User", staff):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": staff,
					"first_name": "Staff",
					"send_welcome_email": 0,
					"roles": [{"role": "HAT Staff"}],
				}
			).insert(ignore_permissions=True)
		self.assertEqual(self.join(), {"ok": True})
		request = self.latest("HAT Join Request")
		self.assertEqual(
			(
				request.join_as,
				request.business_name,
				request.status,
				request.star_rating,
				request.number_of_rooms,
				request.language,
			),
			("Client", f"{PREFIX} Hotel", "New", "4", 80, "en"),
		)
		self.assertEqual(request.nipt, "L12345678A", "spaces and dashes removed, upper case")
		self.assertTrue(request.accepted_terms_on)
		self.assertTrue(
			frappe.db.exists(
				"Notification Log",
				{"for_user": staff, "document_type": "HAT Join Request", "document_name": request.name},
			)
		)

	def test_join_checks_the_form(self):
		before = frappe.db.count("HAT Join Request")
		# The honeypot: answered like a success, but nothing is saved.
		self.assertEqual(self.join(website="https://spam.example.com"), {"ok": True})
		self.assertEqual(frappe.db.count("HAT Join Request"), before)
		for bad in (
			{"accept_terms": None},
			{"email": "not-an-email"},
			{"join_as": "Admin"},
			{"business_name": " "},
		):
			with self.assertRaises(frappe.ValidationError, msg=str(bad)):
				self.join(**bad)
		self.assertEqual(frappe.db.count("HAT Join Request"), before)

	def test_join_does_not_tell_who_is_registered(self):
		self.assertEqual(self.join(email="Administrator@example.com"), {"ok": True})

	def test_a_form_opened_before_clients_still_joins_as_client(self):
		self.join(join_as="Hotel", client_sector=None)
		request = self.latest("HAT Join Request")
		self.assertEqual((request.join_as, request.client_sector), ("Client", "Hotel & Accommodation"))

	def test_a_type_outside_the_chosen_sector_is_dropped(self):
		self.join(client_sector="Restaurant & Bar", hotel_type="Resort")
		request = self.latest("HAT Join Request")
		self.assertEqual((request.client_sector, request.hotel_type), ("Restaurant & Bar", None))

	def test_approve_hotel(self):
		self.join()
		request = self.latest("HAT Join Request")
		request.approve()
		request.reload()
		self.assertEqual(request.status, "Approved")
		hotel = frappe.get_doc("Customer", request.customer)
		self.assertEqual(
			(
				hotel.customer_name,
				hotel.customer_group,
				hotel.hat_city,
				hotel.hat_client_sector,
				hotel.hat_star_rating,
				hotel.hat_hotel_type,
			),
			(f"{PREFIX} Hotel", "Hotel & Accommodation", "Tiranë", "Hotel & Accommodation", "4", "Resort"),
		)
		user = frappe.get_doc("User", request.user)
		self.assertEqual(user.hat_hotel, hotel.name)
		self.assertIn("Hotel", frappe.get_roles(user.name))
		self.assertTrue(
			frappe.db.exists(
				"User Permission", {"user": user.name, "allow": "Customer", "for_value": hotel.name}
			)
		)
		with self.assertRaises(frappe.ValidationError):
			request.approve()

	def test_approve_distributor_is_not_verified(self):
		self.join(
			join_as="Distributor",
			business_name=f"{PREFIX} Distributor",
			nipt="K87654321B",
			email="dist.web.test@example.com",
			supplies="Dairy",
		)
		request = self.latest("HAT Join Request")
		self.assertFalse(request.star_rating)
		request.approve()
		request.reload()
		distributor = frappe.get_doc("Supplier", request.supplier)
		self.assertEqual(
			(distributor.supplier_group, distributor.hat_verified, distributor.tax_id),
			("Distributor", 0, "K87654321B"),
		)
		self.assertEqual(frappe.db.get_value("User", request.user, "hat_distributor"), distributor.name)

	def test_approve_stops_for_an_existing_user(self):
		existing = "existing.web.test@example.com"
		if not frappe.db.exists("User", existing):
			frappe.get_doc(
				{"doctype": "User", "email": existing, "first_name": "Existing", "send_welcome_email": 0}
			).insert(ignore_permissions=True)
		self.join(email=existing)
		request = self.latest("HAT Join Request")
		with self.assertRaises(frappe.ValidationError):
			request.approve()
		self.assertFalse(frappe.db.exists("Customer", f"{PREFIX} Hotel"))

	def test_approve_stops_for_a_registered_nipt(self):
		self.join()
		first = self.latest("HAT Join Request")
		first.approve()
		self.join(business_name=f"{PREFIX} Hotel Two", email="ana2.web.test@example.com")
		second = self.latest("HAT Join Request")
		with self.assertRaises(frappe.ValidationError):
			second.approve()
		self.assertFalse(frappe.db.exists("Customer", f"{PREFIX} Hotel Two"))

	def test_reject(self):
		self.join()
		request = self.latest("HAT Join Request")
		with self.assertRaises(frappe.ValidationError):
			request.reject(" ")
		request.reject("Not a hotel")
		request.reload()
		self.assertEqual((request.status, request.rejection_reason), ("Rejected", "Not a hotel"))

	def test_contact_message(self):
		frappe.set_user("Guest")
		self.assertEqual(
			website.contact(full_name="Ben", email="ben.web@example.com", message="Hello <b>there</b>"),
			{"ok": True},
		)
		frappe.set_user("Administrator")
		message = self.latest("HAT Contact Message")
		self.assertEqual(
			(message.full_name, message.message, message.subject, message.status),
			("Ben", "Hello there", "Hello there", "New"),
		)

	def test_guests_cannot_read_requests(self):
		self.join()
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			frappe.get_list("HAT Join Request")

	def test_home_page(self):
		from frappe.website.serve import get_response
		from frappe.website.utils import get_home_page

		# "/" is the website for logged-in users too ...
		response = get_response("/")
		self.assertEqual(response.status_code, 200)
		self.assertIn("/desk/hatix", response.get_data(as_text=True))
		# ... but logging in still lands in the desk, and only guests get the website as home.
		frappe.local.flags.home_page = None
		self.assertNotEqual(get_home_page(), "index")
		frappe.set_user("Guest")
		frappe.local.flags.home_page = None
		self.assertEqual(get_home_page(), "index")
		self.assertEqual(get_response("/").status_code, 200)
		# Other pages resolve as before.
		self.assertEqual(get_response("hotels").status_code, 200)
		self.assertEqual(get_response("no-such-page-here").status_code, 404)

	def test_old_messages_are_deleted(self):
		self.join()
		self.join(business_name=f"{PREFIX} Approved", nipt="M11111111M", email="kept.web.test@example.com")
		old, approved = frappe.get_all("HAT Join Request", order_by="creation desc", limit=2, pluck="name")[
			::-1
		]
		frappe.get_doc("HAT Join Request", approved).approve()
		frappe.set_user("Guest")
		website.contact(full_name="Old", email="old.web@example.com", message="Old message")
		frappe.set_user("Administrator")
		message = self.latest("HAT Contact Message").name
		long_ago = frappe.utils.add_days(frappe.utils.now_datetime(), -website.KEEP_DAYS - 1)
		for doctype, name in (
			("HAT Join Request", old),
			("HAT Join Request", approved),
			("HAT Contact Message", message),
		):
			frappe.db.set_value(doctype, name, "creation", long_ago, update_modified=False)
		website.delete_old_messages()
		self.assertFalse(frappe.db.exists("HAT Join Request", old))
		self.assertFalse(frappe.db.exists("HAT Contact Message", message))
		self.assertTrue(frappe.db.exists("HAT Join Request", approved))
