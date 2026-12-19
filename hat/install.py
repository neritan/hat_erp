import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import add_permission, update_permission_property

from hat.setup.catalogue import CATALOGUE, COUNTIES
from hat.verification import badge_name

APP_NAME = "Hatix Marketplace"
LOGO = "/assets/hat/images/hatix-logo-horizontal-dark.png"
FAVICON = "/assets/hat/images/hatix-favicon-32.png"
SPLASH = "/assets/hat/images/hatix-splash-icon-512.png"

ROLES = ("HAT Staff", "Hotel", "Distributor")


def after_install():
	set_branding()
	setup()
	from hat.navigation import setup as setup_navigation

	setup_navigation()


def before_tests():
	"""bench run-tests: a new site (CI) hasn't been through the setup wizard, so ERPNext's basics
	(units of measure, a company, the fiscal year) are missing. Complete it, as every real Hatix site
	has been. Does nothing on a site that is already set up."""
	if frappe.is_setup_complete():
		return
	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	year = frappe.utils.getdate().year
	setup_complete(
		{
			"language": "English",
			"country": "Albania",
			"timezone": "Europe/Tirane",
			"currency": "ALL",
			"full_name": "Test Admin",
			"email": "test.admin@example.com",
			"password": frappe.generate_hash(length=16),
			"company_name": "_Test Hatix",
			"company_abbr": "_TH",
			"chart_of_accounts": "Standard",
			"fy_start_date": f"{year}-01-01",
			"fy_end_date": f"{year}-12-31",
		}
	)
	frappe.db.commit()  # nosemgrep: the test site keeps its setup for the whole run


def after_migrate():
	setup()
	# After the model sync, so a new site already has its modules and the HAT roles.
	from hat.navigation import setup as setup_navigation

	setup_navigation()


def setup():
	"""Everything HAT needs on a site. Safe to run repeatedly."""
	create_roles()
	ensure_root_groups()
	create_party_groups()
	set_verification_defaults()
	create_custom_fields(get_custom_fields(), update=True)
	from hat.users import backfill as backfill_user_structures

	backfill_user_structures()
	create_item_groups()
	create_territories()
	set_role_permissions()
	set_doctype_properties()
	create_workflows()
	create_certifications()
	create_attributes()
	set_product_kinds()
	create_masters("HAT Allergen", "allergen_name", ALLERGENS)
	create_masters("HAT Dietary Tag", "tag_name", [(t, None) for t in DIETARY_TAGS])
	from hat.clients import create_client_sectors

	create_client_sectors()
	from hat.setup.contract_templates import create_contract_templates

	create_contract_templates()


# Product links show the product name, not the item code (HAT-FB-0001 means nothing to users):
# in the dropdown (name in bold, code below) and in the field once a product is chosen.
DOCTYPE_PROPERTIES = (("Item", "show_title_field_in_link", 1, "Check"),)
# Item codes are numbered like the imports (HAT-FB-0001...): a new Item may leave the code empty and
# `set_item_code` gives it the next one in its category.
FIELD_PROPERTIES = (
	("Item", "item_code", "reqd", 0, "Check"),
	(
		"Item",
		"item_code",
		"description",
		"Leave empty to number it automatically per category, like HAT-FB-0001",
		"Small Text",
	),
	# ERPNext's Tax ID is the Albanian NIPT
	*(
		prop
		for doctype in ("Supplier", "Customer")
		for prop in (
			(doctype, "tax_id", "label", "NIPT", "Data"),
			(
				doctype,
				"tax_id",
				"description",
				"Albanian tax identification number, e.g. L12345678A",
				"Small Text",
			),
		)
	),
)


def set_doctype_properties():
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	for doctype, prop, value, property_type in DOCTYPE_PROPERTIES:
		if frappe.get_meta(doctype).get(prop) != value:
			make_property_setter(
				doctype, None, prop, value, property_type, for_doctype=True, validate_fields_for_doctype=False
			)
	for doctype, fieldname, prop, value, property_type in FIELD_PROPERTIES:
		if frappe.get_meta(doctype).get_field(fieldname).get(prop) != value:
			make_property_setter(
				doctype, fieldname, prop, value, property_type, validate_fields_for_doctype=False
			)


def restore_field_properties(doc=None, method=None):
	"""Stock Settings on_update: ERPNext sets Item Code back to required when items are named by
	code (erpnext.utilities.naming.set_by_naming_series); HAT keeps it optional (HAT-125)."""
	set_doctype_properties()


def create_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(
				ignore_permissions=True
			)


# Root tree nodes ERPNext normally creates in its setup wizard. HAT builds its groups under
# them, so make sure they exist even when the wizard hasn't been run yet.
ROOT_GROUPS = (
	("Customer Group", "customer_group_name", "All Customer Groups"),
	("Supplier Group", "supplier_group_name", "All Supplier Groups"),
	("Item Group", "item_group_name", "All Item Groups"),
	("Territory", "territory_name", "All Territories"),
)


def ensure_root_groups():
	for doctype, name_field, name in ROOT_GROUPS:
		if not frappe.db.exists(doctype, name):
			frappe.get_doc({"doctype": doctype, name_field: name, "is_group": 1}).insert(
				ignore_permissions=True
			)


def create_party_groups():
	"""Distributors are suppliers in "Distributor". Clients are customers in the sector groups under
	Commercial, created with the sectors (hat.clients.create_client_sectors)."""
	for doctype, name, parent_field in (("Supplier Group", "Distributor", "parent_supplier_group"),):
		if not frappe.db.exists(doctype, name):
			frappe.get_doc(
				{
					"doctype": doctype,
					doctype.lower().replace(" ", "_") + "_name": name,
					parent_field: f"All {doctype}s",
					"is_group": 0,
				}
			).insert(ignore_permissions=True)


def get_custom_fields():
	hotel_only = "eval:hat.clients.is_client_doc(doc)"
	distributor_only = "eval:doc.supplier_group=='Distributor'"
	return {
		"Customer": [
			# Clients (docs/specs/clients.md): the "Hotel" group holds every client business; the
			# sector says what kind it is and which details apply
			dict(
				fieldname="hat_hotel_section",
				fieldtype="Section Break",
				label="Client Details",
				insert_after="language",
				depends_on=hotel_only,
				collapsible=0,
			),
			dict(
				fieldname="hat_client_sector",
				fieldtype="Link",
				label="Sector",
				options="HAT Client Sector",
				insert_after="hat_hotel_section",
				in_standard_filter=1,
			),
			dict(
				fieldname="hat_hotel_type",
				fieldtype="Link",
				label="Type",
				options="HAT Client Type",
				insert_after="hat_client_sector",
				in_standard_filter=1,
			),
			dict(
				fieldname="hat_star_rating",
				fieldtype="Select",
				label="Stars",
				options="\n1\n2\n3\n4\n5",
				insert_after="hat_hotel_type",
				in_standard_filter=1,
				depends_on="eval:hat.clients.has(doc, 'has_stars_rooms')",
			),
			dict(
				fieldname="hat_number_of_rooms",
				fieldtype="Int",
				label="Number of Rooms",
				insert_after="hat_star_rating",
				depends_on="eval:hat.clients.has(doc, 'has_stars_rooms')",
			),
			dict(
				fieldname="hat_seats",
				fieldtype="Int",
				label="Seats",
				description="Restaurant seats, or guests for catering and events",
				insert_after="hat_number_of_rooms",
				depends_on="eval:hat.clients.has(doc, 'has_seats')",
			),
			dict(fieldname="hat_hotel_column", fieldtype="Column Break", insert_after="hat_seats"),
			dict(
				fieldname="hat_city",
				fieldtype="Data",
				label="City",
				insert_after="hat_hotel_column",
				in_standard_filter=1,
			),
			dict(
				fieldname="hat_latitude",
				fieldtype="Float",
				label="Latitude",
				precision="6",
				insert_after="hat_city",
			),
			dict(
				fieldname="hat_longitude",
				fieldtype="Float",
				label="Longitude",
				precision="6",
				insert_after="hat_latitude",
			),
			# Read-only hotel profile, rendered by hat.bundle.js (hat.profile.render_tab)
			dict(
				fieldname="hat_profile_tab",
				fieldtype="Tab Break",
				label="Client Profile",
				insert_after="supplier_numbers",
				depends_on=hotel_only,
			),
			dict(fieldname="hat_profile_html", fieldtype="HTML", insert_after="hat_profile_tab"),
		],
		"Supplier": [
			dict(
				fieldname="hat_distributor_section",
				fieldtype="Section Break",
				label="Distributor Details",
				insert_after="image",  # first tab, before Defaults: the Settings tab is back office only
				depends_on=distributor_only,
			),
			dict(
				fieldname="hat_categories",
				fieldtype="Table MultiSelect",
				label="Categories Supplied",
				options="HAT Category",
				insert_after="hat_distributor_section",
			),
			dict(
				fieldname="hat_coverage",
				fieldtype="Table MultiSelect",
				label="Delivery Coverage",
				options="HAT Coverage Area",
				insert_after="hat_categories",
			),
			dict(
				fieldname="hat_sectors_served",
				fieldtype="Table MultiSelect",
				label="Sectors Served",
				options="HAT Sector Served",
				insert_after="hat_coverage",
				description="The kinds of clients you sell to. Leave empty to serve every sector.",
			),
			dict(
				fieldname="hat_minimum_order",
				fieldtype="Currency",
				label="Minimum Order",
				insert_after="hat_sectors_served",
			),
			dict(
				fieldname="hat_distributor_column", fieldtype="Column Break", insert_after="hat_minimum_order"
			),
			# Given by an approved HATix Verification Request (hat/verification.py), never ticked by hand
			dict(
				fieldname="hat_verified",
				fieldtype="Check",
				label=badge_name(),
				insert_after="hat_distributor_column",
				in_standard_filter=1,
				permlevel=1,
				read_only=1,
				no_copy=1,
			),
			dict(
				fieldname="hat_verified_until",
				fieldtype="Date",
				label="Verified Until",
				insert_after="hat_verified",
				permlevel=1,
				read_only=1,
				no_copy=1,
				depends_on="hat_verified",
				description="The badge is removed after this date plus the grace days in Hatix Settings, unless the distributor renews it.",
			),
			dict(
				fieldname="hat_verification_request",
				fieldtype="Link",
				label="Verification Request",
				options="HATix Verification Request",
				insert_after="hat_verified_until",
				permlevel=1,
				read_only=1,
				no_copy=1,
				depends_on="hat_verification_request",
			),
			# Kept in step with the distributor's contracts (hat/contracts.py): with Require an Active
			# Contract on in Hatix Settings, only distributors with this sell
			dict(
				fieldname="hat_contract_active",
				fieldtype="Check",
				label="Active Contract",
				insert_after="hat_verification_request",
				permlevel=1,
				read_only=1,
				no_copy=1,
				depends_on=distributor_only,
				description="Ticked while the distributor has an active contract with Hatix.",
			),
			dict(
				fieldname="hat_average_rating",
				fieldtype="Rating",
				label="Average Rating from Clients",
				insert_after="hat_contract_active",
				read_only=1,
				no_copy=1,
			),
			dict(
				fieldname="hat_rating_count",
				fieldtype="Int",
				label="Number of Ratings",
				insert_after="hat_average_rating",
				read_only=1,
				no_copy=1,
			),
			# Read-only distributor profile, rendered by hat.bundle.js (hat.profile.render_tab)
			dict(
				fieldname="hat_profile_tab",
				fieldtype="Tab Break",
				label="Distributor Profile",
				insert_after="customer_numbers",
				depends_on=distributor_only,
			),
			dict(fieldname="hat_profile_html", fieldtype="HTML", insert_after="hat_profile_tab"),
			# Commission agreed with the distributor per category (docs/specs/commission.md): HAT staff
			# edit it, the distributor reads it, hotels don't see it (permission level 1)
			dict(
				fieldname="hat_commission_tab",
				fieldtype="Tab Break",
				label="Commission",
				insert_after="hat_profile_html",
				depends_on=distributor_only,
				permlevel=1,
			),
			# The contract whose terms are in force (docs/specs/contracts.md): once set, the terms below
			# change only through a new contract
			dict(
				fieldname="hat_contract",
				fieldtype="Link",
				label="Terms from Contract",
				options="HAT Distributor Contract",
				insert_after="hat_commission_tab",
				permlevel=1,
				read_only=1,
				no_copy=1,
				depends_on="hat_contract",
				description="The terms below come from this contract. To change them, make a new contract.",
			),
			dict(
				fieldname="hat_commission_rates",
				fieldtype="Table",
				label="Agreed Commission Rates",
				options="HAT Category Commission",
				insert_after="hat_contract",
				permlevel=1,
				read_only_depends_on="eval:doc.hat_contract",
				description="Rates agreed with this distributor. They win over the category rates in Hatix "
				"Settings, for the category and every category under it.",
			),
			dict(
				fieldname="hat_commission_reductions",
				fieldtype="Table",
				label="Agreed Reductions by Order Amount",
				options="HAT Commission Reduction",
				insert_after="hat_commission_rates",
				permlevel=1,
				read_only_depends_on="eval:doc.hat_contract",
				description="If this distributor has rows here, they replace the reductions in Hatix "
				"Settings for its orders.",
			),
		],
		# The one hotel or distributor a marketplace user belongs to (see hat/users.py). Shown and
		# required by role through hat.users.needs_structure in hat.bundle.js.
		"User": [
			dict(
				fieldname="hat_structure_section",
				fieldtype="Section Break",
				label="Hatix",
				insert_after="roles",
				depends_on="eval:hat.users.needs_structure(doc)",
			),
			dict(
				fieldname="hat_hotel",
				fieldtype="Link",
				label="Client",
				options="Customer",
				insert_after="hat_structure_section",
				depends_on="eval:hat.users.needs_structure(doc, 'Hotel')",
				mandatory_depends_on="eval:hat.users.needs_structure(doc, 'Hotel')",
				description="The client this user works for. A client user belongs to exactly one client.",
			),
			dict(
				fieldname="hat_distributor",
				fieldtype="Link",
				label="Distributor",
				options="Supplier",
				insert_after="hat_hotel",
				depends_on="eval:hat.users.needs_structure(doc, 'Distributor')",
				mandatory_depends_on="eval:hat.users.needs_structure(doc, 'Distributor')",
				description="The distributor this user works for. A distributor user belongs to exactly one distributor.",
			),
		],
		"Item Group": [
			dict(
				fieldname="hat_product_kind",
				fieldtype="Select",
				label="HAT Product Kind",
				options="\nFood\nChemical",
				insert_after="parent_item_group",
				description="Food listings declare storage, shelf life and allergens; chemicals a safety data sheet. Empty: as the parent category.",
			),
		],
	}


def create_item_groups():
	for category, subcategories in CATALOGUE.items():
		ensure_item_group(category, "All Item Groups", is_group=1)
		for subcategory, groups in subcategories.items():
			ensure_item_group(subcategory, category, is_group=1 if groups else 0)
			for group in groups:
				ensure_item_group(group, subcategory, is_group=0)


def ensure_item_group(name, parent, is_group):
	if not frappe.db.exists("Item Group", name):
		frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": name,
				"parent_item_group": parent,
				"is_group": is_group,
			}
		).insert(ignore_permissions=True)


def create_territories():
	"""Albania's counties under the Albania territory, used for coverage and hotel regions."""
	if not frappe.db.exists("Territory", "Albania"):
		frappe.get_doc(
			{
				"doctype": "Territory",
				"territory_name": "Albania",
				"parent_territory": "All Territories",
				"is_group": 1,
			}
		).insert(ignore_permissions=True)
	elif not frappe.db.get_value("Territory", "Albania", "is_group"):
		frappe.db.set_value("Territory", "Albania", "is_group", 1)
	for county in COUNTIES:
		if not frappe.db.exists("Territory", county):
			frappe.get_doc(
				{
					"doctype": "Territory",
					"territory_name": county,
					"parent_territory": "Albania",
					"is_group": 0,
				}
			).insert(ignore_permissions=True)


# What hotels and distributors may do on ERPNext records. Their own Customer/Supplier is
# enforced with User Permissions, so a hotel only sees its own requests and ratings.
ERPNEXT_PERMISSIONS = {
	"Customer": {
		"Hotel": ("read", "write"),
		"Distributor": ("read",),
		"HAT Staff": ("read", "write", "create"),
	},
	"Supplier": {
		"Hotel": ("read",),
		"Distributor": ("read", "write"),
		"HAT Staff": ("read", "write", "create"),
	},
	# The Hotels and Distributors lists are filtered and grouped by these, so the roles must read them
	"Customer Group": {"Hotel": ("read",), "Distributor": ("read",), "HAT Staff": ("read",)},
	"Supplier Group": {"Hotel": ("read",), "Distributor": ("read",), "HAT Staff": ("read",)},
	"Item Group": {"Hotel": ("read",), "Distributor": ("read",), "HAT Staff": ("read",)},
	"Item": {"Hotel": ("read",), "Distributor": ("read",), "HAT Staff": ("read", "write", "create")},
	"Territory": {"Hotel": ("read",), "Distributor": ("read",), "HAT Staff": ("read",)},
	"Address": {
		"Hotel": ("read", "write", "create"),
		"Distributor": ("read",),
		"HAT Staff": ("read", "write", "create"),
	},
	"UOM": {"Hotel": ("read",), "Distributor": ("read",), "HAT Staff": ("read",)},
	# Listing variants pick their attribute values from these
	"Item Attribute": {
		"Hotel": ("read",),
		"Distributor": ("read",),
		"HAT Staff": ("read", "write", "create"),
	},
	# Listings name the producer; distributors may add a missing one, as they add missing products
	"Brand": {
		"Hotel": ("read",),
		"Distributor": ("read", "create"),
		"HAT Staff": ("read", "write", "create"),
	},
}


def set_role_permissions():
	for doctype, roles in ERPNEXT_PERMISSIONS.items():
		for role, ptypes in roles.items():
			if not frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
				add_permission(doctype, role, 0)
			for ptype in ptypes:
				update_permission_property(doctype, role, 0, ptype, 1, validate=False)
	# Only HAT staff can mark a distributor as verified
	if not frappe.db.exists("Custom DocPerm", {"parent": "Supplier", "role": "HAT Staff", "permlevel": 1}):
		add_permission("Supplier", "HAT Staff", 1)
	update_permission_property("Supplier", "HAT Staff", 1, "write", 1, validate=False)
	# HAT staff manage the marketplace's users. Level 1 holds the roles: hat.users limits staff to
	# the Hotel and Distributor roles and to users that have no other
	for permlevel, ptypes in ((0, ("read", "write", "create")), (1, ("read", "write"))):
		if not frappe.db.exists(
			"Custom DocPerm", {"parent": "User", "role": "HAT Staff", "permlevel": permlevel}
		):
			add_permission("User", "HAT Staff", permlevel)
		for ptype in ptypes:
			update_permission_property("User", "HAT Staff", permlevel, ptype, 1, validate=False)
	# Distributors read their agreed commission rates and their badge with its end date, read-only
	if not frappe.db.exists("Custom DocPerm", {"parent": "Supplier", "role": "Distributor", "permlevel": 1}):
		add_permission("Supplier", "Distributor", 1)
	for doctype in BACK_OFFICE_TABS:
		move_fields(doctype)
		restrict_tabs(doctype)


# Hotels and distributors don't see the accounting and ERP tabs of their own Customer / Supplier
# form: those fields move to a permission level only the back-office roles have, so they are
# neither shown to them nor saved from them.
BACK_OFFICE_TABS = {
	"Supplier": ("accounting_tab", "tax_tab", "settings_tab"),
	"Customer": ("accounting_tab", "tax_tab", "settings_tab", "sales_team_tab"),
}
BACK_OFFICE_PERMLEVEL = 2
MARKETPLACE_ROLES = ("Hotel", "Distributor")
# Fields they keep, moved out of those tabs: field -> the field it follows on the Details tab
FIELD_MOVES = {
	"Supplier": {"tax_id": "country"},  # the NIPT
	"Customer": {"tax_id": "territory"},
}


def move_fields(doctype):
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	current = [field.fieldname for field in frappe.get_meta(doctype).fields]
	order = list(current)
	for fieldname, after in FIELD_MOVES.get(doctype, {}).items():
		order.remove(fieldname)
		order.insert(order.index(after) + 1, fieldname)
	if order != current:
		make_property_setter(
			doctype,
			None,
			"field_order",
			frappe.as_json(order),
			"Data",
			for_doctype=True,
			validate_fields_for_doctype=False,
		)


def restrict_tabs(doctype):
	from frappe.custom.doctype.property_setter.property_setter import make_property_setter

	in_tab = False
	for field in frappe.get_meta(doctype).fields:
		if field.fieldtype == "Tab Break":
			in_tab = field.fieldname in BACK_OFFICE_TABS[doctype]
		if in_tab and not field.fieldname.startswith("hat_") and field.permlevel != BACK_OFFICE_PERMLEVEL:
			make_property_setter(
				doctype,
				field.fieldname,
				"permlevel",
				BACK_OFFICE_PERMLEVEL,
				"Int",
				validate_fields_for_doctype=False,
			)
		elif not in_tab and field.permlevel == BACK_OFFICE_PERMLEVEL:
			# moved out of a back-office tab (FIELD_MOVES): open to hotels and distributors again
			frappe.db.delete(
				"Property Setter",
				{"doc_type": doctype, "field_name": field.fieldname, "property": "permlevel"},
			)
			frappe.clear_cache(doctype=doctype)
	# every other role keeps what it had on those fields
	for perm in frappe.get_all(
		"Custom DocPerm",
		filters={"parent": doctype, "permlevel": 0, "read": 1, "role": ("not in", MARKETPLACE_ROLES)},
		fields=["role", "write"],
	):
		if not frappe.db.exists(
			"Custom DocPerm", {"parent": doctype, "role": perm.role, "permlevel": BACK_OFFICE_PERMLEVEL}
		):
			add_permission(doctype, perm.role, BACK_OFFICE_PERMLEVEL)
		if perm.write:
			update_permission_property(doctype, perm.role, BACK_OFFICE_PERMLEVEL, "write", 1, validate=False)


WORKFLOWS = {
	"HAT Partnership": {
		"states": {
			"Draft": "HAT Staff",
			"Proposed": "HAT Staff",
			"Active": "HAT Staff",
			"Suspended": "HAT Staff",
			"Rejected": "HAT Staff",
			"Terminated": "HAT Staff",
		},
		"transitions": [
			("Draft", "Propose", "Proposed", ("HAT Staff",), None),
			("Proposed", "Approve", "Active", ("HAT Staff",), None),
			("Proposed", "Reject", "Rejected", ("HAT Staff",), None),
			("Active", "Suspend", "Suspended", ("HAT Staff",), None),
			("Suspended", "Reactivate", "Active", ("HAT Staff",), None),
			("Active", "Terminate", "Terminated", ("HAT Staff",), None),
			("Suspended", "Terminate", "Terminated", ("HAT Staff",), None),
		],
	},
	"HAT Order Request": {
		# The role that may edit the document while it sits in each state
		"states": {
			"Draft": "Hotel",
			"Sent": "Distributor",
			"Quoted": "HAT Staff",
			"Accepted": "HAT Staff",
			"Delivered": "HAT Staff",
			"Completed": "HAT Staff",
			"Rejected": "HAT Staff",
			"Cancelled": "HAT Staff",
		},
		"transitions": [
			("Draft", "Send to Distributor", "Sent", ("Hotel", "HAT Staff"), None),
			(
				"Sent",
				"Send Quote",
				"Quoted",
				("Distributor", "HAT Staff"),
				"doc.request_type == 'Request for Quotation'",
			),
			("Sent", "Accept Order", "Accepted", ("Distributor", "HAT Staff"), "doc.request_type == 'Order'"),
			("Sent", "Decline", "Rejected", ("Distributor", "HAT Staff"), None),
			("Quoted", "Accept Quote", "Accepted", ("Hotel", "HAT Staff"), None),
			("Quoted", "Reject Quote", "Rejected", ("Hotel", "HAT Staff"), None),
			("Accepted", "Mark Delivered", "Delivered", ("Distributor", "HAT Staff"), None),
			("Delivered", "Confirm Receipt", "Completed", ("Hotel", "HAT Staff"), None),
			# Something came short: the client enters what arrived (hat_order_request.confirm_receipt)
			("Delivered", "Delivered in Part", "Completed", ("Hotel", "HAT Staff"), None),
			("Draft", "Cancel", "Cancelled", ("Hotel", "HAT Staff"), None),
			("Sent", "Cancel", "Cancelled", ("Hotel", "HAT Staff"), None),
			("Quoted", "Cancel", "Cancelled", ("Hotel", "HAT Staff"), None),
		],
	},
}


def create_workflows():
	for doctype, spec in WORKFLOWS.items():
		for state in spec["states"]:
			if not frappe.db.exists("Workflow State", state):
				frappe.get_doc({"doctype": "Workflow State", "workflow_state_name": state}).insert(
					ignore_permissions=True
				)
		for _state, action, _next, _roles, _cond in spec["transitions"]:
			if not frappe.db.exists("Workflow Action Master", action):
				frappe.get_doc({"doctype": "Workflow Action Master", "workflow_action_name": action}).insert(
					ignore_permissions=True
				)

		name = doctype
		workflow = (
			frappe.get_doc("Workflow", name)
			if frappe.db.exists("Workflow", name)
			else frappe.new_doc("Workflow")
		)
		workflow.update(
			{
				"workflow_name": name,
				"document_type": doctype,
				"workflow_state_field": "status",
				"is_active": 1,
				"send_email_alert": 0,
			}
		)
		workflow.set(
			"states",
			[
				{"state": state, "doc_status": "0", "allow_edit": role}
				for state, role in spec["states"].items()
			],
		)
		workflow.set(
			"transitions",
			[
				{
					"state": state,
					"action": action,
					"next_state": next_state,
					"allowed": role,
					"allow_self_approval": 1,
					"condition": condition,
				}
				for state, action, next_state, roles, condition in spec["transitions"]
				for role in roles
			],
		)
		workflow.save(ignore_permissions=True)


def set_branding():
	"""Brand the site with the Hatix logo, leaving any value already set alone."""
	set_if_empty(
		"Website Settings",
		{
			"app_name": APP_NAME,
			"app_logo": LOGO,
			"favicon": FAVICON,
			"splash_image": SPLASH,
		},
	)
	set_if_empty("Navbar Settings", {"app_logo": LOGO})


def set_verification_defaults():
	"""Fill the badge name and grace days in Hatix Settings once. A grace of 0 is a choice, so only a
	value never stored is filled, never an empty-looking one."""
	from hat.verification import DEFAULT_BADGE, DEFAULT_GRACE_DAYS

	for field, value in (
		("verification_badge_name", DEFAULT_BADGE),
		("verification_grace_days", DEFAULT_GRACE_DAYS),
	):
		if not frappe.db.exists("Singles", {"doctype": "HAT Settings", "field": field}):
			frappe.db.set_single_value("HAT Settings", field, value)


def set_if_empty(doctype, values):
	doc = frappe.get_single(doctype)
	changed = False
	for field, value in values.items():
		# "Frappe" is the framework's default app_name, not a user's choice
		if doc.get(field) in (None, "", "Frappe"):
			doc.set(field, value)
			changed = True
	if changed:
		doc.flags.ignore_mandatory = True
		doc.save(ignore_permissions=True)


# Starter list of HAT Certification: (name, issued by, what it proves). Hatix staff add more in the desk.
CERTIFICATIONS = (
	("EU Organic", "EU Regulation 2018/848", "Produced and processed under the EU organic farming rules."),
	("HACCP", "Codex Alimentarius", "The producer controls food safety hazards at every step of production."),
	("ISO 22000", "ISO", "Certified food safety management system."),
	("FSSC 22000", "Foundation FSSC", "Food safety system certification recognised by the GFSI."),
	("BRCGS Food Safety", "BRCGS", "Global food safety standard, often required by hotel and retail chains."),
	("IFS Food", "IFS", "International Featured Standard for food safety and quality."),
	("ISO 9001", "ISO", "Certified quality management system."),
	("ISO 14001", "ISO", "Certified environmental management system."),
	("Halal", "Halal certification body", "Prepared according to Islamic dietary law."),
	("Kosher", "Kosher certification agency", "Prepared according to Jewish dietary law."),
	("Vegan", "V-Label or similar", "Contains no animal ingredients."),
	("Gluten Free", "AOECS Crossed Grain", "Safe for people with coeliac disease (under 20 mg/kg gluten)."),
	(
		"PDO / DOP",
		"European Union",
		"Protected Designation of Origin: made in its region by the traditional method.",
	),
	("PGI / IGP", "European Union", "Protected Geographical Indication: linked to its region of origin."),
	("Fairtrade", "Fairtrade International", "Farmers and workers received fair prices and conditions."),
	(
		"Rainforest Alliance",
		"Rainforest Alliance",
		"Grown on farms meeting environmental and social standards.",
	),
	("MSC", "Marine Stewardship Council", "Fish and seafood from sustainable fisheries."),
	("CE Marking", "European Union", "The equipment meets EU safety, health and environmental requirements."),
	(
		"EU Ecolabel",
		"European Union",
		"Lower environmental impact over its life cycle, e.g. cleaning products.",
	),
	("FSC", "Forest Stewardship Council", "Wood or paper from responsibly managed forests."),
	(
		"OEKO-TEX Standard 100",
		"OEKO-TEX",
		"Textiles tested for harmful substances, e.g. bed linen and towels.",
	),
)


def create_certifications():
	"""Add the starter certifications that are missing; never overwrite Hatix's edits."""
	for name, issuer, description in CERTIFICATIONS:
		if not frappe.db.exists("HAT Certification", name):
			frappe.get_doc(
				{
					"doctype": "HAT Certification",
					"certification_name": name,
					"issuer": issuer,
					"description": description,
				}
			).insert(ignore_permissions=True)


# Attribute names distributors pick on a listing variant; the values are typed on the listing.
ATTRIBUTES = (
	"Type",
	"Line",
	"Label",
	"Model",
	"Weight",
	"Size",
	"Length",
	"Portions",
	"Packaging",
	"Kit",
	"Colour",
	"Flavour",
	"Filling",
	"Fruit",
	"Scent",
	"Shape",
	"Material",
	"Prongs",
	"Connection",
)


def create_attributes():
	"""Add the attribute names that are missing (ERPNext already ships Colour and Size)."""
	for name in ATTRIBUTES:
		if not frappe.db.exists("Item Attribute", name):
			frappe.get_doc({"doctype": "Item Attribute", "attribute_name": name}).insert(
				ignore_permissions=True
			)


# Categories whose listings are food or chemicals (docs/specs/listing-facts-insights.md); the
# categories under them inherit it. Set only while empty, so Hatix can change it.
PRODUCT_KINDS = {"Ushqim & Pije": "Food", "Kimikate & Detergjente": "Chemical"}

# The 14 allergens food labels must show (EU Regulation 1169/2011, Annex II)
ALLERGENS = (
	("Gluten", "Cereals containing gluten: wheat, rye, barley, oats, spelt, kamut"),
	("Crustaceans", "Prawns, crabs, lobster, crayfish"),
	("Eggs", None),
	("Fish", None),
	("Peanuts", None),
	("Soybeans", None),
	("Milk", "Including lactose"),
	("Nuts", "Almonds, hazelnuts, walnuts, cashews, pecans, Brazil nuts, pistachios, macadamia"),
	("Celery", None),
	("Mustard", None),
	("Sesame", None),
	("Sulphites", "Sulphur dioxide and sulphites above 10 mg/kg or 10 mg/l"),
	("Lupin", None),
	("Molluscs", "Mussels, oysters, squid, snails"),
)

DIETARY_TAGS = ("Vegan", "Vegetarian", "Gluten-free", "Lactose-free", "Halal", "Kosher", "Sugar-free")


def set_product_kinds():
	for group, kind in PRODUCT_KINDS.items():
		if frappe.db.exists("Item Group", group) and not frappe.db.get_value(
			"Item Group", group, "hat_product_kind"
		):
			frappe.db.set_value("Item Group", group, "hat_product_kind", kind, update_modified=False)


def create_masters(doctype, fieldname, rows):
	"""Add the starter records that are missing; never overwrite Hatix's edits."""
	for name, description in rows:
		if not frappe.db.exists(doctype, name):
			doc = {"doctype": doctype, fieldname: name}
			if description:
				doc["description"] = description
			frappe.get_doc(doc).insert(ignore_permissions=True)
