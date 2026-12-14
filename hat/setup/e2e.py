"""Logins and data the end-to-end scenarios need beyond the demo (e2e/README.md).

	bench --site <site> execute hat.setup.e2e.create_verification_logins
	bench --site <site> execute hat.setup.e2e.reset_verification

The verification scenarios (e2e/scenarios/*/verification-*.yaml) need a distributor without the
Verified by HATix badge, so they never touch the demo distributors the other scenarios order from,
and a HAT staff login to review its request.
"""

import frappe

from hat.setup.demo import DEMO_PASSWORD

VERIFY_DISTRIBUTOR = "E2E Verification Distributor"
VERIFY_USER = "demo.verify.distributor@example.com"
STAFF_USER = "demo.staff@example.com"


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
