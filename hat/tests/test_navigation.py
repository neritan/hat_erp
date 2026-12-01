import unittest
from unittest.mock import patch

import frappe

from hat.boot import keep_marketplace_users_in_hatix
from hat.navigation import HAT_MODULE, desk_layout_permission


def frappe16_bootinfo():
	"""The parts of a Frappe 16 boot that offer other apps and workspaces."""
	return frappe._dict(
		app_data=[{"app_name": "hat"}, {"app_name": "erpnext"}],
		workspaces={
			"pages": [{"name": "Hatix", "module": HAT_MODULE}, {"name": "Selling", "module": "Selling"}]
		},
		workspace_sidebar_item={"hatix": {"items": [1]}, "selling": {"items": [1]}},
		desktop_icons=[
			frappe._dict(label="Hatix Marketplace", app="hat"),
			frappe._dict(label="Hatix", app=None),
			frappe._dict(label="Selling", app="erpnext"),
			frappe._dict(label="Organization", app=None),
		],
	)


class TestHatixOnlyNavigation(unittest.TestCase):
	def boot_as(self, roles):
		bootinfo = frappe16_bootinfo()
		bootinfo.user = {
			"can_create": ["Workspace", "Desktop Icon", "HAT Cart"],
			"can_write": ["Workspace Sidebar"],
		}
		with patch("hat.boot.frappe.get_roles", return_value=roles):
			keep_marketplace_users_in_hatix(bootinfo)
		return bootinfo

	def test_hotel_and_distributor_get_only_hatix(self):
		for role in ("Hotel", "Distributor"):
			bootinfo = self.boot_as([role, "All"])
			self.assertEqual([a["app_name"] for a in bootinfo.app_data], ["hat"])
			self.assertEqual([p["name"] for p in bootinfo.workspaces["pages"]], ["Hatix"])
			self.assertEqual(list(bootinfo.workspace_sidebar_item), ["hatix"])
			self.assertEqual([i.label for i in bootinfo.desktop_icons], ["Hatix Marketplace", "Hatix"])
			self.assertEqual(bootinfo.user, {"can_create": ["HAT Cart"], "can_write": []})

	def test_staff_keep_the_whole_desk(self):
		bootinfo = self.boot_as(["Hotel", "HAT Staff"])
		self.assertEqual(bootinfo.workspaces, frappe16_bootinfo().workspaces)
		self.assertEqual(bootinfo.user["can_create"], ["Workspace", "Desktop Icon", "HAT Cart"])

	def test_frappe17_boot_without_frappe16_keys(self):
		bootinfo = frappe._dict(app_data=[{"app_name": "hat"}, {"app_name": "erpnext"}])
		with patch("hat.boot.frappe.get_roles", return_value=["Hotel"]):
			keep_marketplace_users_in_hatix(bootinfo)
		self.assertEqual(bootinfo, {"app_data": [{"app_name": "hat"}]})


class TestDeskLayoutPermission(unittest.TestCase):
	def allowed(self, roles, doc, ptype):
		with patch("hat.navigation.frappe.get_roles", return_value=roles):
			return desk_layout_permission(frappe._dict(doc), ptype)

	def test_hotel_and_distributor_see_only_hatix(self):
		hatix = {"doctype": "Workspace", "name": "Hatix", "module": HAT_MODULE}
		selling = {"doctype": "Workspace", "name": "Selling", "module": "Selling"}
		for role in ("Hotel", "Distributor"):
			self.assertIs(self.allowed([role], hatix, "read"), True)
			self.assertIs(self.allowed([role], selling, "read"), False)
			self.assertIs(
				self.allowed([role], {"doctype": "Workspace Sidebar", "name": "Hatix"}, "read"), True
			)
			self.assertIs(
				self.allowed([role], {"doctype": "Workspace Sidebar", "name": "Selling"}, "read"), False
			)

	def test_hotel_and_distributor_cannot_add_or_change_workspaces(self):
		for doctype in ("Workspace", "Workspace Sidebar", "Desktop Icon", "Desktop Layout"):
			doc = {"doctype": doctype, "name": "Mine", "module": HAT_MODULE}
			for ptype in ("create", "write", "delete"):
				self.assertIs(self.allowed(["Hotel"], doc, ptype), False)
				self.assertIs(self.allowed(["Distributor"], doc, ptype), False)

	def test_staff_keep_their_rights(self):
		doc = {"doctype": "Workspace", "name": "Selling", "module": "Selling"}
		for roles in (["HAT Staff"], ["Hotel", "System Manager"], ["Desk User"]):
			self.assertIs(self.allowed(roles, doc, "create"), True)
			self.assertIs(self.allowed(roles, doc, "read"), True)
