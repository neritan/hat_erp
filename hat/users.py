"""One structure per marketplace user.

A client user (role Hotel) works for exactly one client (a Customer in a client group, see
hat/clients.py) and a distributor user
for exactly one distributor (a Supplier in the "Distributor" group). The structure is chosen on the
User form (`hat_hotel` / `hat_distributor`) when the user gets the Hotel or Distributor role, and
HAT keeps the user's User Permission in step with it: that permission is what limits the user to
their own hotel's or distributor's records.

HAT staff and System Managers are left alone: they work across every hotel and distributor, and a
User Permission would shut them out of all the others.

HAT staff manage the marketplace's users (see `has_permission` and `check_staff_changes`): they
add and change the people of clients and distributors, and give or take away the Hotel and
Distributor roles. Every other role, and the users that have one (staff, System Managers), stay
with the System Manager: whoever can set roles could otherwise make themselves System Manager.
"""

import frappe
from frappe import _
from frappe.permissions import AUTOMATIC_ROLES

from hat.clients import is_client
from hat.navigation import is_marketplace_only

# role: (User field, linked doctype)
STRUCTURES = {
	"Hotel": ("hat_hotel", "Customer"),
	"Distributor": ("hat_distributor", "Supplier"),
}
PARTY_DOCTYPES = ("Customer", "Supplier")
STAFF_ROLE = "HAT Staff"
# What HAT staff may give, take away, and find on the users they edit: the marketplace roles and
# the ones Frappe gives everybody
STAFF_MANAGED_ROLES = frozenset(STRUCTURES) | (frozenset(AUTOMATIC_ROLES) - {"Administrator"})


def structure_label(role):
	"""What a role's structure is called: users of the Hotel role work for a client."""
	return _("Client") if role == "Hotel" else _(role)


def get_structure_role(roles):
	"""The Hotel or Distributor role of a marketplace-only user, or None for everyone else."""
	roles = set(roles)
	if not is_marketplace_only(roles):
		return None
	return next(role for role in STRUCTURES if role in roles)


def is_staff_only(user=None):
	"""HAT staff who are not System Managers: they manage marketplace users only."""
	user = user or frappe.session.user
	if user == "Administrator":
		return False
	roles = frappe.get_roles(user)
	return STAFF_ROLE in roles and "System Manager" not in roles


def saved_roles(user):
	return set(frappe.get_all("Has Role", filters={"parenttype": "User", "parent": user}, pluck="role"))


def has_permission(doc, ptype=None, user=None, debug=False):
	"""User: HAT staff read every user, and change only marketplace users and themselves."""
	user = user or frappe.session.user
	if ptype in (None, "read", "select", "print", "email", "export", "report"):
		return True
	if not is_staff_only(user) or doc.is_new() or doc.name == user:
		return True
	return saved_roles(doc.name) <= STAFF_MANAGED_ROLES


def check_staff_changes(doc):
	"""HAT staff give and take away only the Hotel and Distributor roles, and change no staff or
	System Manager user but themselves."""
	editor = frappe.session.user
	if not is_staff_only(editor):
		return
	before = set() if doc.is_new() else saved_roles(doc.name)
	if before and doc.name != editor and not before <= STAFF_MANAGED_ROLES:
		frappe.throw(
			_("Only a System Manager can change {0}.").format(frappe.bold(doc.name)),
			frappe.PermissionError,
		)
	changed = sorted((before ^ {row.role for row in doc.roles}) - STAFF_MANAGED_ROLES)
	if changed:
		frappe.throw(
			_("Only a System Manager can give or take away these roles: {0}").format(
				", ".join(frappe.bold(_(role)) for role in changed)
			),
			frappe.PermissionError,
		)


def validate(doc, method=None):
	"""User validate: a marketplace user has one role, Hotel or Distributor, and its structure."""
	check_staff_changes(doc)
	roles = {row.role for row in doc.roles}
	if not is_marketplace_only(roles):
		return
	if all(role in roles for role in STRUCTURES):
		frappe.throw(
			_(
				"{0} can belong to one client or one distributor, not both. Keep only the Hotel (client) or the Distributor role."
			).format(frappe.bold(doc.name)),
			title=_("One structure per user"),
		)
	role = get_structure_role(roles)
	field, _doctype = STRUCTURES[role]
	for other, (other_field, *_rest) in STRUCTURES.items():
		if other != role:
			doc.set(other_field, None)

	value = doc.get(field)
	if not value:
		frappe.throw(
			_("Choose the {0} that {1} belongs to.").format(
				structure_label(role).lower(), frappe.bold(doc.name)
			),
			title=_("Missing {0}").format(structure_label(role)),
		)
	if not belongs(role, value):
		frappe.throw(_("{0} is not a {1}").format(frappe.bold(value), structure_label(role).lower()))


def belongs(role, name):
	"""Whether the Customer or Supplier `name` is a structure of the role: a client for Hotel, a
	distributor for Distributor."""
	if role == "Hotel":
		return is_client(name)
	return frappe.db.get_value("Supplier", name, "supplier_group") == "Distributor"


def sync_permission(doc, method=None):
	"""User on_update: the user's only Customer / Supplier permission is their structure."""
	role = get_structure_role(row.role for row in doc.roles)
	if not role:
		return
	field, doctype, *_rest = STRUCTURES[role]
	value = doc.get(field)
	if not value:
		return

	kept = False
	for perm in frappe.get_all(
		"User Permission",
		filters={"user": doc.name, "allow": ("in", PARTY_DOCTYPES)},
		fields=["name", "allow", "for_value", "is_default"],
	):
		if not kept and perm.allow == doctype and perm.for_value == value:
			kept = True
			if not perm.is_default:
				frappe.db.set_value("User Permission", perm.name, "is_default", 1)
		else:
			frappe.delete_doc("User Permission", perm.name, ignore_permissions=True)
	if not kept:
		# Default: the desk fills the user's own client or distributor into new documents
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": doc.name,
				"allow": doctype,
				"for_value": value,
				"is_default": 1,
			}
		).insert(ignore_permissions=True)


def backfill():
	"""after_migrate: fill an empty structure from the user's one matching User Permission.

	Users set up before the structure fields existed were linked by hand. Users with none, or with
	several, stay empty, and the User form asks for the structure the next time they are saved.
	"""
	for role, (field, doctype) in STRUCTURES.items():
		users = frappe.get_all(
			"Has Role", filters={"parenttype": "User", "role": role}, pluck="parent", distinct=True
		)
		for user in users:
			if frappe.db.get_value("User", user, field):
				continue
			if get_structure_role(frappe.get_roles(user)) != role:
				continue
			linked = [
				name
				for name in frappe.get_all(
					"User Permission", filters={"user": user, "allow": doctype}, pluck="for_value"
				)
				if belongs(role, name)
			]
			if len(linked) == 1:
				frappe.db.set_value("User", user, field, linked[0], update_modified=False)
