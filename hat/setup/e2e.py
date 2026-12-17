"""Logins and data the end-to-end scenarios need beyond the demo (e2e/README.md).

	bench --site <site> execute hat.setup.e2e.create_verification_logins
	bench --site <site> execute hat.setup.e2e.reset_verification
	bench --site <site> execute hat.setup.e2e.create_contract_logins
	bench --site <site> execute hat.setup.e2e.reset_contracts

The verification scenarios (e2e/scenarios/*/verification-*.yaml) need a distributor without the
Verified by HATix badge, so they never touch the demo distributors the other scenarios order from,
and a HAT staff login to review its request. The contract scenarios (e2e/scenarios/*/contract-*.yaml)
sign a contract with their own distributor, so no demo distributor's commission terms change.
"""

import frappe

from hat.setup.demo import DEMO_PASSWORD

VERIFY_DISTRIBUTOR = "E2E Verification Distributor"
VERIFY_USER = "demo.verify.distributor@example.com"
STAFF_USER = "demo.staff@example.com"
CONTRACT_DISTRIBUTOR = "E2E Contract Distributor"
CONTRACT_USER = "demo.contract.distributor@example.com"


def create_verification_logins(password: str | None = None):
	"""The distributor to verify, its user and a HAT staff user. Safe to run again: existing users
	keep their password unless one is given."""
	if not frappe.db.exists("Supplier", VERIFY_DISTRIBUTOR):
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": VERIFY_DISTRIBUTOR,
				"supplier_group": "Distributor",
				"supplier_type": "Company",
				"country": "Albania",
				"hat_verified": 0,
				"supplier_details": "Distributor of the end-to-end verification scenarios. Not a real business.",
			}
		).insert(ignore_permissions=True)
	make_user(
		VERIFY_USER, "Verify", "Distributor", "Distributor", password, hat_distributor=VERIFY_DISTRIBUTOR
	)
	make_user(STAFF_USER, "Demo", "Staff", "HAT Staff", password)
	frappe.db.commit()  # nosemgrep: a setup command run from bench execute
	print(f"Distributor: {VERIFY_DISTRIBUTOR}\nLogins: {VERIFY_USER}, {STAFF_USER}")


def make_user(email, first_name, last_name, role, password, **fields):
	if frappe.db.exists("User", email):
		user = frappe.get_doc("User", email)
		if role not in [r.role for r in user.roles]:
			user.append("roles", {"role": role})
	else:
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first_name,
				"last_name": last_name,
				"send_welcome_email": 0,
				"roles": [{"role": role}],
			}
		)
		password = password or DEMO_PASSWORD
	if password:
		user.new_password = password
	user.update(fields)
	user.flags.ignore_permissions = True
	user.flags.ignore_password_policy = True
	user.save()


def reset_verification():
	"""Start the verification scenarios again from "Apply": delete the test distributor's requests
	and take its badge away. Only touches the E2E distributor."""
	frappe.db.set_value(
		"Supplier",
		VERIFY_DISTRIBUTOR,
		{"hat_verified": 0, "hat_verified_until": None, "hat_verification_request": None},
	)
	for name in frappe.get_all(
		"HATix Verification Request", filters={"distributor": VERIFY_DISTRIBUTOR}, pluck="name"
	):
		frappe.delete_doc("HATix Verification Request", name, ignore_permissions=True, force=True)
	frappe.db.commit()  # nosemgrep: a setup command run from bench execute
	print(f"{VERIFY_DISTRIBUTOR}: no requests, no badge")


def create_contract_logins(password: str | None = None):
	"""A verified distributor with a NIPT, an address and a representative, so the contract is filled
	in, its user and the HAT staff user. Safe to run again."""
	if not frappe.db.exists("Supplier", CONTRACT_DISTRIBUTOR):
		frappe.get_doc(
			{
				"doctype": "Supplier",
				"supplier_name": CONTRACT_DISTRIBUTOR,
				"supplier_group": "Distributor",
				"supplier_type": "Company",
				"country": "Albania",
				"tax_id": "L00000000E",
				"hat_verified": 1,
				"supplier_details": "Distributor of the end-to-end contract scenarios. Not a real business.",
			}
		).insert(ignore_permissions=True)
	links = [{"link_doctype": "Supplier", "link_name": CONTRACT_DISTRIBUTOR}]
	if not frappe.db.get_value("Supplier", CONTRACT_DISTRIBUTOR, "supplier_primary_address"):
		address = frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": CONTRACT_DISTRIBUTOR,
				"address_type": "Billing",
				"address_line1": "Rruga e Durresit 1",
				"city": "Tirane",
				"country": "Albania",
				"is_primary_address": 1,
				"links": links,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Supplier", CONTRACT_DISTRIBUTOR, "supplier_primary_address", address.name)
	if not frappe.db.get_value("Supplier", CONTRACT_DISTRIBUTOR, "supplier_primary_contact"):
		contact = frappe.get_doc(
			{
				"doctype": "Contact",
				"first_name": "Contract",
				"last_name": "Signer",
				"is_primary_contact": 1,
				"email_ids": [{"email_id": CONTRACT_USER, "is_primary": 1}],
				"links": links,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("Supplier", CONTRACT_DISTRIBUTOR, "supplier_primary_contact", contact.name)
	make_user(
		CONTRACT_USER,
		"Contract",
		"Distributor",
		"Distributor",
		password,
		hat_distributor=CONTRACT_DISTRIBUTOR,
	)
	make_user(STAFF_USER, "Demo", "Staff", "HAT Staff", password)
	frappe.db.commit()  # nosemgrep: a setup command run from bench execute
	print(f"Distributor: {CONTRACT_DISTRIBUTOR}\nLogins: {CONTRACT_USER}, {STAFF_USER}")


def reset_contracts():
	"""Start the contract scenarios again: delete the test distributor's contracts and clear the
	commission terms they set. Only touches the E2E contract distributor."""
	frappe.db.set_value("Supplier", CONTRACT_DISTRIBUTOR, {"hat_contract": None, "hat_contract_active": 0})
	supplier = frappe.get_doc("Supplier", CONTRACT_DISTRIBUTOR)
	supplier.hat_commission_rates = []
	supplier.hat_commission_reductions = []
	supplier.flags.hat_contract = True
	supplier.save(ignore_permissions=True)
	names = frappe.get_all(
		"HAT Distributor Contract", filters={"distributor": CONTRACT_DISTRIBUTOR}, pluck="name"
	)
	# Test contracts only: signed ones too, so past the rule that keeps them, and their renewal links
	for name in names:
		frappe.db.set_value("HAT Distributor Contract", name, {"renewed_from": None, "renewed_by": None})
	for name in names:
		frappe.delete_doc(
			"HAT Distributor Contract", name, ignore_permissions=True, force=True, ignore_on_trash=True
		)
	frappe.db.commit()  # nosemgrep: a setup command run from bench execute
	print(f"{CONTRACT_DISTRIBUTOR}: no contracts, no commission terms")
