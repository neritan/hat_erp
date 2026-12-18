# Copyright (c) 2026, HAT and Contributors
# See license.txt

import frappe
from frappe.tests import IntegrationTestCase

from hat.tests.test_cart import make_distributor, make_hotel

PREFIX = "_Test HAT Structure"
EMAIL = PREFIX.lower().replace(" ", ".")


def new_user(email, roles, **fields):
	return frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": email.split("@")[0],
			"send_welcome_email": 0,
			"roles": [{"role": role} for role in roles],
			**fields,
		}
	)


def party_permissions(user):
	return sorted(
		(p.allow, p.for_value)
		for p in frappe.get_all(
			"User Permission",
			filters={"user": user, "allow": ("in", ("Customer", "Supplier"))},
			fields=["allow", "for_value"],
		)
	)


class TestUserStructure(IntegrationTestCase):
	"""A hotel or distributor user belongs to exactly one hotel or distributor (hat/users.py)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.other_hotel = make_hotel(f"{PREFIX} Other Hotel")
		cls.dist = make_distributor(f"{PREFIX} Distributor")

	def setUp(self):
		# Each test creates its users from scratch
		for user in frappe.get_all("User", filters={"name": ("like", f"{EMAIL}.%")}, pluck="name"):
			frappe.db.delete("User Permission", {"user": user})
			frappe.delete_doc("User", user, force=True, ignore_permissions=True)

	def test_hotel_user_needs_a_hotel(self):
		user = new_user(f"{EMAIL}.nohotel@example.com", ["Hotel"])
		self.assertRaises(frappe.ValidationError, user.insert, ignore_permissions=True)

	def test_distributor_user_needs_a_distributor(self):
		user = new_user(f"{EMAIL}.nodist@example.com", ["Distributor"])
		self.assertRaises(frappe.ValidationError, user.insert, ignore_permissions=True)

	def test_hotel_and_distributor_roles_together_are_refused(self):
		user = new_user(
			f"{EMAIL}.both@example.com",
			["Hotel", "Distributor"],
			hat_hotel=self.hotel,
			hat_distributor=self.dist,
		)
		self.assertRaises(frappe.ValidationError, user.insert, ignore_permissions=True)

	def test_structure_must_be_of_the_right_group(self):
		user = new_user(f"{EMAIL}.wrong@example.com", ["Distributor"], hat_distributor=self.hotel)
		self.assertRaises(frappe.ValidationError, user.insert, ignore_permissions=True)

	def test_the_structure_is_the_users_default(self):
		# So the desk fills it into new documents, e.g. a distributor's new listing
		user = new_user(f"{EMAIL}.default@example.com", ["Distributor"], hat_distributor=self.dist)
		user.insert(ignore_permissions=True)
		self.assertEqual(
			frappe.db.get_value(
				"User Permission", {"user": user.name, "allow": "Supplier"}, ["for_value", "is_default"]
			),
			(self.dist, 1),
		)

	def test_user_permission_follows_the_structure(self):
		user = new_user(f"{EMAIL}.hotel@example.com", ["Hotel"], hat_hotel=self.hotel)
		user.insert(ignore_permissions=True)
		self.assertEqual(party_permissions(user.name), [("Customer", self.hotel)])

		# A permission added by hand to another hotel goes on the next save
		frappe.get_doc(
			{"doctype": "User Permission", "user": user.name, "allow": "Customer", "for_value": self.other_hotel}
		).insert(ignore_permissions=True)
		user.reload()
		user.hat_hotel = self.other_hotel
		user.save(ignore_permissions=True)
		self.assertEqual(party_permissions(user.name), [("Customer", self.other_hotel)])

	def test_distributor_gets_its_supplier_permission(self):
		user = new_user(f"{EMAIL}.dist@example.com", ["Distributor"], hat_distributor=self.dist)
		user.insert(ignore_permissions=True)
		self.assertEqual(party_permissions(user.name), [("Supplier", self.dist)])
		self.assertIsNone(user.hat_hotel)

	def test_staff_need_no_structure(self):
		user = new_user(f"{EMAIL}.staff@example.com", ["Hotel", "Distributor", "HAT Staff"])
		user.insert(ignore_permissions=True)
		self.assertEqual(party_permissions(user.name), [])


class TestStaffManageUsers(IntegrationTestCase):
	"""HAT staff manage the marketplace's users, and nothing above them (hat/users.py)."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Staff Hotel")

	def setUp(self):
		frappe.set_user("Administrator")
		for user in frappe.get_all("User", filters={"name": ("like", f"{EMAIL}.%")}, pluck="name"):
			frappe.db.delete("User Permission", {"user": user})
			frappe.delete_doc("User", user, force=True, ignore_permissions=True)
		self.staff = new_user(f"{EMAIL}.staffer@example.com", ["HAT Staff"]).insert().name
		self.manager = new_user(f"{EMAIL}.manager@example.com", ["System Manager"]).insert().name

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_staff_add_a_client_user(self):
		frappe.set_user(self.staff)
		user = new_user(f"{EMAIL}.newclient@example.com", ["Hotel"], hat_hotel=self.hotel).insert()
		user.reload()
		user.first_name = "Renamed"
		user.save()
		self.assertEqual(frappe.db.get_value("User", user.name, "first_name"), "Renamed")

	def test_staff_cannot_give_other_roles(self):
		frappe.set_user(self.staff)
		user = new_user(f"{EMAIL}.client@example.com", ["Hotel"], hat_hotel=self.hotel).insert()
		user.append("roles", {"role": "System Manager"})
		self.assertRaises(frappe.PermissionError, user.save)
		user = new_user(f"{EMAIL}.admin@example.com", ["System Manager"])
		self.assertRaises(frappe.PermissionError, user.insert)

	def test_staff_cannot_make_themselves_system_manager(self):
		frappe.set_user(self.staff)
		me = frappe.get_doc("User", self.staff)
		me.append("roles", {"role": "System Manager"})
		self.assertRaises(frappe.PermissionError, me.save)

	def test_staff_read_but_cannot_change_a_system_manager(self):
		frappe.set_user(self.staff)
		manager = frappe.get_doc("User", self.manager)
		self.assertTrue(frappe.has_permission("User", "read", manager))
		self.assertFalse(frappe.has_permission("User", "write", manager))
		manager.new_password = "Another-Passw0rd!"
		self.assertRaises(frappe.PermissionError, manager.save)
