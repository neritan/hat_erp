"""HAT-132: the Construction & Renovation categories, and their commission rate (band 4 to 8%,
midpoint 6%) in Hatix Settings, unless HAT staff already set one."""

import frappe

from hat.install import create_item_groups

CATEGORY = "Ndërtim & Rinovim"
RATE = 6


def execute():
	# after_migrate creates them too, but it runs after the patches
	create_item_groups()
	settings = frappe.get_single("HAT Settings")
	if any(row.item_group == CATEGORY for row in settings.category_commissions):
		return
	settings.append("category_commissions", {"item_group": CATEGORY, "commission_rate": RATE})
	settings.save(ignore_permissions=True)
