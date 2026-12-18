import frappe


def execute():
	"""A user's client or distributor permission becomes their default, so the desk fills it into
	new documents (a distributor's new listing, a client's quote request)."""
	for perm in frappe.get_all(
		"User Permission",
		filters={"allow": ("in", ("Customer", "Supplier")), "is_default": 0},
		fields=["name", "user", "allow"],
	):
		# Only the user's one permission of that kind: several stay as they are
		if frappe.db.count("User Permission", {"user": perm.user, "allow": perm.allow}) == 1:
			frappe.db.set_value("User Permission", perm.name, "is_default", 1, update_modified=False)
