"""HAT-133: clients beyond hotels (docs/specs/clients.md).

The single "Hotel" customer group becomes "Hotel & Accommodation", one of the sector groups under
Commercial (Restaurant & Bar, Catering & Events and Other are created next to it). Each client gets
a sector, from its old Property Type (Restaurant or Bar: Restaurant & Bar) or its group, and moves
to that sector's group. Join requests "as Hotel" become "as Client". Quote requests, order requests
and quotes get their client's sector and type."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from hat.clients import ACCOMMODATION, create_client_sectors, ensure_commercial_group, group_sectors
from hat.install import get_custom_fields

OLD_GROUP = "Hotel"


def sector_of(client_type, default=ACCOMMODATION):
	if client_type and frappe.db.exists("HAT Client Type", client_type):
		return frappe.db.get_value("HAT Client Type", client_type, "sector")
	return default


def execute():
	ensure_commercial_group()
	if frappe.db.exists("Customer Group", OLD_GROUP) and not frappe.db.exists(
		"Customer Group", ACCOMMODATION
	):
		frappe.rename_doc("Customer Group", OLD_GROUP, ACCOMMODATION, force=True)
	# after_migrate does these too, but it runs after the patches
	create_client_sectors()
	# Type was a Select of hotel types; now a Link to HAT Client Type. Both keep the name as text,
	# but Frappe refuses to change a custom field's type, so it is switched here.
	if frappe.db.get_value("Custom Field", "Customer-hat_hotel_type", "fieldtype") == "Select":
		frappe.db.set_value(
			"Custom Field",
			"Customer-hat_hotel_type",
			{"fieldtype": "Link", "options": "HAT Client Type"},
			update_modified=False,
		)
		frappe.clear_cache(doctype="Customer")
	create_custom_fields(get_custom_fields(), update=True)

	groups = group_sectors()
	sector_groups = {sector: group for group, sector in groups.items()}
	for client in frappe.get_all(
		"Customer",
		filters={"customer_group": ("in", list(groups))},
		fields=["name", "customer_group", "hat_client_sector", "hat_hotel_type"],
	):
		client_type = client.hat_hotel_type
		if client_type and not frappe.db.exists("HAT Client Type", client_type):
			client_type = None
		sector = client.hat_client_sector or sector_of(client_type, groups[client.customer_group])
		frappe.db.set_value(
			"Customer",
			client.name,
			{
				"hat_client_sector": sector,
				"hat_hotel_type": client_type,
				"customer_group": sector_groups.get(sector, client.customer_group),
			},
			update_modified=False,
		)

	frappe.db.set_value("HAT Join Request", {"join_as": "Hotel"}, "join_as", "Client", update_modified=False)
	for request in frappe.get_all(
		"HAT Join Request",
		filters={"join_as": "Client", "client_sector": ("is", "not set")},
		fields=["name", "hotel_type"],
	):
		frappe.db.set_value(
			"HAT Join Request",
			request.name,
			"client_sector",
			sector_of(request.hotel_type) if request.hotel_type else None,
			update_modified=False,
		)

	clients = {
		c.name: c
		for c in frappe.get_all(
			"Customer",
			filters={"customer_group": ("in", list(groups))},
			fields=["name", "hat_client_sector", "hat_hotel_type"],
		)
	}
	for doctype in ("HAT Quote Request", "HAT Order Request", "HAT Quote"):
		for row in frappe.get_all(doctype, fields=["name", "hotel"]):
			client = clients.get(row.hotel)
			if client:
				frappe.db.set_value(
					doctype,
					row.name,
					{"client_sector": client.hat_client_sector, "client_type": client.hat_hotel_type},
					update_modified=False,
				)
