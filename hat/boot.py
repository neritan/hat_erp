import frappe

from hat.navigation import DESK_LAYOUT_DOCTYPES, HAT_MODULE, HATIX_SIDEBAR, is_marketplace_only
from hat.theme import boot as boot_theme
from hat.verification import boot as boot_verification


def boot_session(bootinfo):
	keep_marketplace_users_in_hatix(bootinfo)
	fix_erpnext_app_route(bootinfo)
	boot_theme(bootinfo)
	boot_verification(bootinfo)
	boot_client_sectors(bootinfo)


def keep_marketplace_users_in_hatix(bootinfo):
	"""Hotels and distributors only work in Hatix (see hat/navigation.py), so the desk offers them
	Hatix alone: on the apps screen, and on Frappe 16 also among the workspaces, the sidebars and the
	desktop's icons. Their module profile hides the other modules' doctypes, but Frappe 16 still
	showed ERPNext's icons (Selling, Stock, Accounting...) on /desk, because each of those sidebars
	links to something they may open, such as Customer or Item. ERPNext's app opened its Home
	workspace, which the module profile hides: the desk then showed "No permission for Page"."""
	if not is_marketplace_only(frappe.get_roles()):
		return
	bootinfo["app_data"] = [app for app in bootinfo.get("app_data") or [] if app.get("app_name") == "hat"]

	workspaces = bootinfo.get("workspaces")
	if isinstance(workspaces, dict) and isinstance(workspaces.get("pages"), list):
		workspaces["pages"] = [page for page in workspaces["pages"] if page.get("module") == HAT_MODULE]

	sidebars = bootinfo.get("workspace_sidebar_item")
	if isinstance(sidebars, dict):
		bootinfo["workspace_sidebar_item"] = {
			key: sidebar for key, sidebar in sidebars.items() if key == HATIX_SIDEBAR.lower()
		}

	# They can't add or change workspaces, sidebars or desktop icons (hat.navigation.desk_layout_permission),
	# so the desk doesn't offer it either.
	user = bootinfo.get("user")
	if isinstance(user, dict):
		for key in ("can_create", "can_write", "can_delete", "can_import"):
			if isinstance(user.get(key), list):
				user[key] = [doctype for doctype in user[key] if doctype not in DESK_LAYOUT_DOCTYPES]

	icons = bootinfo.get("desktop_icons")
	if isinstance(icons, list):
		bootinfo["desktop_icons"] = [
			icon
			for icon in icons
			if icon.get("app") == "hat" or (icon.get("label") or "") in (HATIX_SIDEBAR, "Hatix Marketplace")
		]


def fix_erpnext_app_route(bootinfo):
	"""ERPNext's app_home is /desk, which in Frappe 17 is the apps screen itself, so clicking the
	ERPNext icon there does nothing. Send it to ERPNext's Home workspace instead."""
	for app in bootinfo.get("app_data") or []:
		if (
			app.get("app_name") == "erpnext"
			and (app.get("app_route") or "").rstrip("/") == "/desk"
			and frappe.db.exists("Workspace", "Home")
		):
			app["app_route"] = "/desk/home"


def boot_client_sectors(bootinfo):
	"""Which details each client sector has, so forms show Stars, Rooms and Seats as the sector is
	chosen (hat.clients.has in hat.bundle.js)."""
	rows = frappe.get_all(
		"HAT Client Sector", fields=["name", "has_stars_rooms", "has_seats", "customer_group"]
	)
	bootinfo["hat_client_sectors"] = {
		row.name: {
			"has_stars_rooms": row.has_stars_rooms,
			"has_seats": row.has_seats,
			"customer_group": row.customer_group,
		}
		for row in rows
	}
	# {client customer group: sector}
	bootinfo["hat_client_groups"] = {row.customer_group: row.name for row in rows if row.customer_group}
