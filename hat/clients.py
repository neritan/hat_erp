"""Clients: the businesses that buy on Hatix (docs/specs/clients.md).

A client is a Customer in one of the client customer groups: under "Commercial", one group per
sector (Hotel & Accommodation, Restaurant & Bar, ...), named like the sector. The client's sector
and group always agree: choosing one sets the other. Each client also has a type within its sector.
A distributor may limit the sectors it serves; with none chosen it serves every sector.

The role of client users is still called "Hotel" (internal id).
"""

import frappe
from frappe import _

COMMERCIAL = "Commercial"
ACCOMMODATION = "Hotel & Accommodation"
RESTAURANT_BAR = "Restaurant & Bar"

# sector: (sort order, has stars and rooms, has seats, types)
SECTORS = {
	ACCOMMODATION: (
		1,
		1,
		1,
		["Hotel", "Resort", "Boutique Hotel", "Apartments", "Guesthouse", "Hostel"],
	),
	RESTAURANT_BAR: (2, 0, 1, ["Restaurant", "Bar", "Café", "Fast Food", "Beach Club"]),
	"Catering & Events": (3, 0, 1, ["Catering", "Event Venue", "Wedding Hall", "Canteen"]),
	"Other": (4, 0, 0, ["Other"]),
}


def ensure_commercial_group():
	"""Commercial holds the client groups, so it must be a group itself."""
	if not frappe.db.exists("Customer Group", COMMERCIAL):
		frappe.get_doc(
			{
				"doctype": "Customer Group",
				"customer_group_name": COMMERCIAL,
				"parent_customer_group": "All Customer Groups",
				"is_group": 1,
			}
		).insert(ignore_permissions=True)
	elif not frappe.db.get_value("Customer Group", COMMERCIAL, "is_group"):
		group = frappe.get_doc("Customer Group", COMMERCIAL)
		group.is_group = 1
		group.save(ignore_permissions=True)


def ensure_customer_group(name):
	"""A client group under Commercial (an existing group of that name is moved there)."""
	if not frappe.db.exists("Customer Group", name):
		frappe.get_doc(
			{
				"doctype": "Customer Group",
				"customer_group_name": name,
				"parent_customer_group": COMMERCIAL,
				"is_group": 0,
			}
		).insert(ignore_permissions=True)
	elif frappe.db.get_value("Customer Group", name, "parent_customer_group") != COMMERCIAL:
		group = frappe.get_doc("Customer Group", name)
		group.parent_customer_group = COMMERCIAL
		group.save(ignore_permissions=True)
	return name


def create_client_sectors():
	"""The sectors, their customer groups and types Hatix starts with. Staff may add more; existing
	ones are left as they are (a sector without a group gets one named like it)."""
	ensure_commercial_group()
	for sector, (order, stars_rooms, seats, types) in SECTORS.items():
		if not frappe.db.exists("HAT Client Sector", sector):
			frappe.get_doc(
				{
					"doctype": "HAT Client Sector",
					"sector_name": sector,
					"sort_order": order,
					"has_stars_rooms": stars_rooms,
					"has_seats": seats,
				}
			).insert(ignore_permissions=True)
		for idx, client_type in enumerate(types, start=1):
			if not frappe.db.exists("HAT Client Type", client_type):
				frappe.get_doc(
					{
						"doctype": "HAT Client Type",
						"type_name": client_type,
						"sector": sector,
						"sort_order": idx,
					}
				).insert(ignore_permissions=True)
	for sector in frappe.get_all(
		"HAT Client Sector", filters={"customer_group": ("is", "not set")}, pluck="name"
	):
		frappe.db.set_value("HAT Client Sector", sector, "customer_group", ensure_customer_group(sector))


def group_sectors():
	"""{customer group: sector} of the client groups."""
	return dict(
		frappe.get_all(
			"HAT Client Sector",
			filters={"customer_group": ("is", "set")},
			fields=["customer_group", "name"],
			as_list=True,
		)
	)


def sector_group(sector):
	"""The customer group of a sector's clients."""
	return frappe.db.get_value("HAT Client Sector", sector or ACCOMMODATION, "customer_group")


def client_groups():
	return list(group_sectors())


def is_client(customer):
	return bool(customer) and frappe.db.get_value("Customer", customer, "customer_group") in group_sectors()


def validate_client(customer):
	if not is_client(customer):
		frappe.throw(_("{0} is not a client").format(frappe.bold(customer)))


def sector_details(sector):
	"""{has_stars_rooms, has_seats} of a sector (both off without one)."""
	values = sector and frappe.db.get_value(
		"HAT Client Sector", sector, ["has_stars_rooms", "has_seats"], as_dict=True
	)
	return values or frappe._dict(has_stars_rooms=0, has_seats=0)


def check_client_details(doc, sector_field, type_field, stars_field, rooms_field, seats_field):
	"""A type belongs to its sector; details the sector doesn't have are cleared."""
	sector = doc.get(sector_field)
	client_type = doc.get(type_field)
	if client_type:
		type_sector = frappe.db.get_value("HAT Client Type", client_type, "sector")
		if not sector:
			doc.set(sector_field, type_sector)
			sector = type_sector
		elif type_sector != sector:
			frappe.throw(
				_("{0} is not a type of the sector {1}").format(
					frappe.bold(_(client_type)), frappe.bold(_(sector))
				)
			)
	details = sector_details(sector)
	if not details.has_stars_rooms:
		doc.set(stars_field, None)
		doc.set(rooms_field, 0)
	if not details.has_seats:
		doc.set(seats_field, 0)


def validate_customer(doc, method=None):
	"""Customer validate: a client's group, sector, type and details agree. A customer is a client
	when it is in a client group or has a sector or type; its group then follows the sector."""
	groups = group_sectors()
	if doc.customer_group not in groups and not doc.hat_client_sector and not doc.hat_hotel_type:
		return
	if not doc.hat_client_sector and not doc.hat_hotel_type:
		# The form asks for it; a client created another way takes its group's sector
		doc.hat_client_sector = groups.get(doc.customer_group) or ACCOMMODATION
	check_client_details(
		doc, "hat_client_sector", "hat_hotel_type", "hat_star_rating", "hat_number_of_rooms", "hat_seats"
	)
	group = frappe.db.get_value("HAT Client Sector", doc.hat_client_sector, "customer_group")
	if group:
		doc.customer_group = group


def client_sector(client):
	return client and frappe.db.get_value("Customer", client, "hat_client_sector")


def sector_limits(distributors=None):
	"""{distributor: {sectors}} for distributors that limit the sectors they serve."""
	filters = {"parenttype": "Supplier", "parentfield": "hat_sectors_served"}
	if distributors is not None:
		filters["parent"] = ("in", list(distributors) or [""])
	limits = {}
	for row in frappe.get_all("HAT Sector Served", filters=filters, fields=["parent", "sector"]):
		limits.setdefault(row.parent, set()).add(row.sector)
	return limits


def serves(distributor, sector):
	"""Whether a distributor serves clients of this sector. No sectors chosen: every sector; a
	client without a sector is served by everyone."""
	if not sector:
		return True
	limits = sector_limits([distributor]).get(distributor)
	return not limits or sector in limits


def serving(distributors, sector):
	"""Of these distributors, the ones serving the sector (order kept)."""
	distributors = list(distributors)
	if not sector:
		return distributors
	limits = sector_limits(distributors)
	return [d for d in distributors if d not in limits or sector in limits[d]]


def serving_condition(field, sector):
	"""SQL: the distributor in `field` serves the sector."""
	if not sector:
		return "1=1"
	served = (
		"select 1 from `tabHAT Sector Served` hss where hss.parenttype = 'Supplier' "
		f"and hss.parentfield = 'hat_sectors_served' and hss.parent = {field}"
	)
	return f"(not exists ({served}) or exists ({served} and hss.sector = {frappe.db.escape(sector)}))"


def check_serves(distributor, client):
	"""Refuse an order or request to a distributor that doesn't serve the client's sector."""
	sector = client_sector(client)
	if not serves(distributor, sector):
		frappe.throw(
			_("{0} does not serve {1} clients").format(
				frappe.bold(frappe.db.get_value("Supplier", distributor, "supplier_name") or distributor),
				frappe.bold(_(sector)),
			)
		)


def get_client_options():
	"""Sectors with their types and details, in order, for forms: [{sector, has_stars_rooms,
	has_seats, types: [type]}]."""
	types = {}
	for row in frappe.get_all(
		"HAT Client Type",
		filters={"disabled": 0},
		fields=["name", "sector"],
		order_by="sort_order asc, name asc",
	):
		types.setdefault(row.sector, []).append(row.name)
	return [
		{
			"sector": row.name,
			"has_stars_rooms": row.has_stars_rooms,
			"has_seats": row.has_seats,
			"types": types.get(row.name, []),
		}
		for row in frappe.get_all(
			"HAT Client Sector",
			filters={"disabled": 0},
			fields=["name", "has_stars_rooms", "has_seats"],
			order_by="sort_order asc, name asc",
		)
	]
