# Copyright (c) 2026, HAT and Contributors
# See license.txt

"""Hotel projects: a quote request described in parts (renovation, event…), sent to every
matching distributor or to selected ones, with questions and site visits, awarded per part or
as a whole. Spec: docs/specs/hotel-projects.md."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, flt, today

from hat.hatix.doctype.hat_quote_request.hat_quote_request import (
	answer_question,
	ask_question,
	get_questions,
)
from hat.tests.test_cart import make_distributor, make_hotel, make_user

PREFIX = "_Test HAT Proj"
DESIGN = "Projektim Arkitektural & Interior Design"
EVENTS = "Organizim Eventesh & Floristë"
EMAIL = PREFIX.lower().replace(" ", ".")


def make_service_distributor(name, *groups):
	make_distributor(name)
	supplier = frappe.get_doc("Supplier", name)
	supplier.set("hat_categories", [{"item_group": g} for g in groups])
	supplier.save(ignore_permissions=True)
	return name


class TestHotelProjects(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.architect = make_service_distributor(f"{PREFIX} Architect", DESIGN)
		cls.studio = make_service_distributor(f"{PREFIX} Studio", DESIGN)
		cls.events = make_service_distributor(f"{PREFIX} Events", EVENTS)
		cls.chef = make_user(f"{EMAIL}.chef@example.com", "Hotel", cls.hotel)
		cls.architect_user = make_user(f"{EMAIL}.architect@example.com", "Distributor", cls.architect)
		cls.studio_user = make_user(f"{EMAIL}.studio@example.com", "Distributor", cls.studio)
		cls.events_user = make_user(f"{EMAIL}.events@example.com", "Distributor", cls.events)
		cls.staff = make_user(f"{EMAIL}.staff@example.com", "HAT Staff")

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("hat_proj_test")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="hat_proj_test")
		super().tearDown()

	def make_project(self, parts=None, publish=True, **values):
		request = frappe.get_doc(
			{
				"doctype": "HAT Quote Request",
				"request_kind": "Project",
				"hotel": self.hotel,
				"title": f"{PREFIX} Lobby renovation",
				"brief": "Renovate the lobby before the season.",
				"quote_deadline": add_days(today(), 7),
				"start_date": add_days(today(), 30),
				"budget": 2_000_000,
				"site_visit": "On request",
				"parts": parts
				or [
					{"title": "Design", "item_group": DESIGN, "description": "Concept and 3D design"},
					{"title": "Furniture plan", "item_group": DESIGN, "description": "Layout and list"},
				],
				**values,
			}
		).insert(ignore_permissions=True)
		if publish:
			request.publish()
		return request

	def make_quote(self, request, distributor, prices, whole=0, only_whole=0, submit=True):
		quote = frappe.get_doc(
			{
				"doctype": "HAT Quote",
				"quote_request": request.name,
				"distributor": distributor,
				"whole_project_price": whole,
				"only_whole": only_whole,
				"parts": [
					{"request_part": part.name, "price": price, "included": "Everything"}
					for part, price in zip(request.parts, prices, strict=True)
				],
			}
		).insert(ignore_permissions=True)
		if submit:
			quote.submit_quote()
		return quote

	def can_read(self, user, request):
		frappe.set_user(user)
		try:
			return frappe.get_doc("HAT Quote Request", request.name).has_permission("read")
		finally:
			frappe.set_user("Administrator")

	# The hotel's project

	def test_a_project_needs_parts_and_no_products(self):
		with self.assertRaisesRegex(frappe.ValidationError, "at least one part"):
			frappe.get_doc(
				{
					"doctype": "HAT Quote Request",
					"request_kind": "Project",
					"hotel": self.hotel,
					"title": "Empty",
					"brief": "x",
					"quote_deadline": add_days(today(), 7),
				}
			).insert(ignore_permissions=True)
		request = self.make_project(publish=False)
		self.assertEqual(len(request.parts), 2)
		self.assertFalse(request.items)

	def test_parts_without_a_category_go_to_hatix_first(self):
		request = self.make_project(
			parts=[{"title": "Lights", "description": "New lights in the lobby"}], publish=False
		)
		request.publish()
		self.assertEqual(request.status, "With Hatix")
		self.assertTrue(
			frappe.db.exists("Notification Log", {"for_user": self.staff, "document_name": request.name})
		)
		self.assertFalse(self.can_read(self.architect_user, request))
		with self.assertRaisesRegex(frappe.ValidationError, "category on every part"):
			request.publish()
		request.parts[0].item_group = DESIGN
		request.save()
		request.publish()
		self.assertEqual(request.status, "Open")
		self.assertTrue(self.can_read(self.architect_user, request))

	def test_open_project_reaches_matching_distributors_only(self):
		request = self.make_project()
		self.assertTrue(self.can_read(self.architect_user, request))
		self.assertTrue(self.can_read(self.studio_user, request))
		self.assertFalse(self.can_read(self.events_user, request))
		frappe.set_user(self.architect_user)
		self.assertIn(request.name, frappe.get_list("HAT Quote Request", pluck="name"))
		frappe.set_user(self.events_user)
		self.assertNotIn(request.name, frappe.get_list("HAT Quote Request", pluck="name"))

	def test_selected_project_reaches_only_the_chosen_distributors(self):
		# the events company gets the whole project, even outside its categories
		request = self.make_project(audience="Selected", invited_distributors=[{"distributor": self.events}])
		self.assertTrue(self.can_read(self.events_user, request))
		self.assertFalse(self.can_read(self.architect_user, request))
		frappe.set_user(self.architect_user)
		self.assertNotIn(request.name, frappe.get_list("HAT Quote Request", pluck="name"))
		frappe.set_user(self.events_user)
		self.assertIn(request.name, frappe.get_list("HAT Quote Request", pluck="name"))
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.ValidationError):
			self.make_quote(request, self.architect, [100, 100])

		# more distributors can be invited after publishing (and are told); none removed
		request.append("invited_distributors", {"distributor": self.studio})
		request.save()
		self.assertTrue(
			frappe.db.exists(
				"Notification Log", {"for_user": self.studio_user, "document_name": request.name}
			)
		)
		request.invited_distributors = request.invited_distributors[1:]
		with self.assertRaisesRegex(frappe.ValidationError, "can't be removed"):
			request.save()

	def test_hotel_user_chooses_distributors_and_publishes(self):
		from frappe.desk.search import search_widget

		frappe.set_user(self.chef)
		found = search_widget(
			"Supplier",
			PREFIX,
			query="hat.hatix.doctype.hat_quote_request.hat_quote_request.distributor_query",
			page_length=20,
		)
		self.assertEqual({row[0] for row in found}, {self.architect, self.studio, self.events})
		request = self.make_project(audience="Selected", invited_distributors=[{"distributor": self.studio}])
		self.assertEqual(request.status, "Open")
		self.assertEqual(request.owner, self.chef)

	def test_reach_warns_about_parts_nobody_supplies(self):
		nobody = (
			frappe.get_doc(
				{
					"doctype": "Item Group",
					"item_group_name": f"{PREFIX} Nobody",
					"parent_item_group": "All Item Groups",
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		request = self.make_project(
			parts=[
				{"title": "Design", "item_group": DESIGN, "description": "Concept"},
				{
					"title": "Lights",
					"item_group": nobody,
					"description": "Air conditioning",
				},
				{"title": "Unsure", "description": "Something"},
			],
			publish=False,
		)
		reach = request.get_reach()
		counts = {row["label"]: row["count"] for row in reach["rows"]}
		self.assertGreaterEqual(counts["Design"], 2)  # the architect and the studio
		self.assertEqual(counts["Lights"], 0)
		self.assertEqual(counts["Unsure"], 0)
		self.assertGreaterEqual(reach["total"], 2)

		frappe.db.set_value("Supplier", self.studio, "hat_verified", 0)
		request.audience = "Selected"
		request.set("invited_distributors", [{"distributor": self.architect}, {"distributor": self.studio}])
		reach = request.get_reach()
		self.assertEqual((reach["total"], reach["not_receiving"]), (1, [self.studio]))

	def test_parts_are_locked_once_published(self):
		request = self.make_project()
		request.parts[0].description = "Something else"
		with self.assertRaisesRegex(frappe.ValidationError, "Parts can only be changed"):
			request.save()

	# The distributor's proposal

	def test_quote_prices_each_part_and_maybe_the_whole(self):
		request = self.make_project()
		quote = self.make_quote(request, self.architect, [300_000, 100_000], submit=False)
		self.assertEqual([p.title for p in quote.parts], ["Design", "Furniture plan"])
		self.assertEqual(quote.total_amount, 400_000)
		quote.parts[1].price = 0
		quote.whole_project_price = 350_000
		with self.assertRaisesRegex(frappe.ValidationError, "price every part"):
			quote.save()
		quote.reload()
		quote.only_whole = 1
		with self.assertRaisesRegex(frappe.ValidationError, "Only as a Whole"):
			quote.save()

	# Comparing and awarding

	def test_award_per_part_sends_one_order_per_winner(self):
		request = self.make_project()
		architect = self.make_quote(request, self.architect, [300_000, 120_000])
		studio = self.make_quote(request, self.studio, [350_000, 90_000])
		data = request.get_comparison()
		self.assertEqual(data["kind"], "Project")
		self.assertEqual(len(data["parts"]), 2)

		design, furniture = (p.name for p in request.parts)
		orders = request.award(parts={design: architect.name, furniture: studio.name})
		self.assertEqual(len(orders), 2)
		by_distributor = {
			frappe.db.get_value("HAT Order Request", o, "distributor"): frappe.get_doc("HAT Order Request", o)
			for o in orders
		}
		line = by_distributor[self.architect].items[0]
		self.assertEqual((line.item_group, line.qty, line.rate), (DESIGN, 1, 300_000))
		self.assertIn("Design", line.description)
		self.assertEqual(by_distributor[self.studio].items[0].rate, 90_000)
		awarded = frappe.get_doc("HAT Quote Request", request.name)
		self.assertEqual(
			[(p.awarded_distributor, p.awarded_price) for p in awarded.parts],
			[(self.architect, 300_000), (self.studio, 90_000)],
		)

	def test_whole_project_award_shares_the_price_over_the_parts(self):
		request = self.make_project()
		architect = self.make_quote(request, self.architect, [300_000, 100_000], whole=360_000, only_whole=1)
		self.make_quote(request, self.studio, [350_000, 90_000])
		with self.assertRaisesRegex(frappe.ValidationError, "only as a whole"):
			request.award(parts={request.parts[0].name: architect.name})
		orders = request.award(whole=architect.name)
		self.assertEqual(len(orders), 1)
		order = frappe.get_doc("HAT Order Request", orders[0])
		self.assertEqual([flt(i.rate) for i in order.items], [270_000, 90_000])
		self.assertEqual(flt(sum(i.rate for i in order.items)), 360_000)

	def test_a_part_needs_a_category_before_the_award(self):
		request = self.make_project(
			parts=[{"title": "Lights", "description": "New lights"}],
			audience="Selected",
			invited_distributors=[{"distributor": self.events}],
		)
		self.assertEqual(request.status, "Open")  # selected: no need to match categories
		quote = self.make_quote(request, self.events, [50_000])
		with self.assertRaisesRegex(frappe.ValidationError, "no category yet"):
			request.award(parts={request.parts[0].name: quote.name})
		request.reload()
		request.parts[0].item_group = EVENTS
		request.save()
		self.assertEqual(len(request.award(parts={request.parts[0].name: quote.name})), 1)

	# Questions and site visits

	def test_questions_are_shared_without_the_askers_name(self):
		request = self.make_project()
		frappe.set_user(self.architect_user)
		question = ask_question(request.name, "Can we keep the floor?")
		visit = ask_question(
			request.name, "Two people", kind="Site Visit", preferred_date=add_days(today(), 2)
		)
		frappe.set_user(self.studio_user)
		self.assertEqual(get_questions(request.name), [])  # nothing answered yet

		frappe.set_user(self.chef)
		hotel_view = get_questions(request.name)
		self.assertEqual({q.distributor_name for q in hotel_view}, {self.architect})
		answer_question(question, "Yes, the floor stays.")
		answer_question(visit, "Tuesday at 10:00")

		frappe.set_user(self.studio_user)
		seen = get_questions(request.name)
		self.assertEqual([q.answer for q in seen], ["Yes, the floor stays."])  # not the site visit
		self.assertIsNone(seen[0].distributor)
		self.assertTrue(
			frappe.db.exists(
				"Notification Log", {"for_user": self.studio_user, "document_name": request.name}
			)
		)
		frappe.set_user(self.architect_user)
		self.assertEqual(len(get_questions(request.name)), 2)
		frappe.set_user(self.events_user)
		with self.assertRaises(frappe.PermissionError):
			get_questions(request.name)

	def test_questions_only_while_open(self):
		request = self.make_project()
		request.close()
		frappe.set_user(self.architect_user)
		with self.assertRaisesRegex(frappe.ValidationError, "while the request is open"):
			ask_question(request.name, "Too late?")
