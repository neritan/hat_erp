# Copyright (c) 2026, HAT and Contributors
# See license.txt

"""Verified by HATix: applying, review, renewal and expiry (docs/specs/verification.md, HAT-131)."""

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, add_years, getdate, today

from hat import verification
from hat.tests.test_cart import make_distributor, make_user
from hat.tests.test_notifications import inbox

PREFIX = "_Test HAT Verify"
EMAIL = PREFIX.lower().replace(" ", ".")
CHECKS = {"nipt_checked": 1, "documents_accepted": 1, "site_visit_done": 1, "fee_paid": 1}


def pdf():
	from io import BytesIO

	from pypdf import PdfWriter

	writer, out = PdfWriter(), BytesIO()
	writer.add_blank_page(width=72, height=72)
	writer.write(out)
	return out.getvalue()


def image(name):
	from io import BytesIO

	from PIL import Image

	out = BytesIO()
	Image.new("RGB", (2, 2)).save(out, "PNG" if name.endswith(".png") else "JPEG")
	return out.getvalue()


def make_file(name, private=1):
	return (
		frappe.get_doc(
			{
				"doctype": "File",
				"file_name": name,
				"content": pdf() if name.endswith(".pdf") else image(name),
				"is_private": private,
			}
		)
		.insert(ignore_permissions=True)
		.file_url
	)


def unverified(name):
	"""A distributor without the badge, with a user of its own."""
	make_distributor(name)
	frappe.db.set_value(
		"Supplier",
		name,
		{"hat_verified": 0, "hat_verified_until": None, "hat_verification_request": None},
	)
	user = make_user(f"{EMAIL}.{frappe.scrub(name)}@example.com", "Distributor", name)
	return user


def add_documents(request):
	request.append(
		"documents", {"document_type": "Business Register Extract (QKB)", "file": make_file("qkb.pdf")}
	)
	request.append(
		"documents", {"document_type": "Wholesale Purchase Invoice", "file": make_file("invoice.jpg")}
	)


class TestVerification(IntegrationTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.staff = make_user(f"{EMAIL}.staff@example.com", "HAT Staff")
		self.grace = frappe.db.get_single_value("HAT Settings", "verification_grace_days")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("HAT Settings", "verification_grace_days", self.grace)

	def apply(self, distributor, user):
		frappe.set_user(user)
		request = frappe.get_doc("HATix Verification Request", verification.start_request(distributor))
		add_documents(request)
		request.save()
		request.send_for_review()
		frappe.set_user("Administrator")
		return frappe.get_doc("HATix Verification Request", request.name)

	def approve(self, request):
		frappe.set_user(self.staff)
		request.update(CHECKS)
		request.site_visit_on = today()
		request.fee_paid_on = today()
		request.save()
		request.approve()
		frappe.set_user("Administrator")
		return request

	def test_apply_review_approve(self):
		name = f"{PREFIX} Flow"
		user = unverified(name)
		frappe.set_user(user)
		self.assertTrue(verification.get_status()["can_apply"])
		request = frappe.get_doc("HATix Verification Request", verification.start_request(name))
		self.assertEqual((request.status, request.request_type), ("Draft", "New"))

		add_documents(request)
		request.save()
		request.send_for_review()
		self.assertEqual(request.status, "Pending Review")
		self.assertIn(
			self.staff, frappe.get_all("Notification Log", {"document_name": request.name}, pluck="for_user")
		)

		# Acceptance 4: the distributor can't approve, nor change the request under review
		self.assertRaises(frappe.PermissionError, request.approve)
		request.reload()
		request.documents[0].note = "changed"
		self.assertRaises(frappe.ValidationError, request.save)

		# Acceptance 5: not before every check is ticked
		frappe.set_user(self.staff)
		request.reload()
		request.nipt_checked = 1
		request.save()
		self.assertEqual((request.nipt_checked_by, str(request.nipt_checked_on)), (self.staff, today()))
		self.assertRaises(frappe.ValidationError, request.approve)
		self.approve(request)

		supplier = frappe.db.get_value(
			"Supplier", name, ["hat_verified", "hat_verified_until", "hat_verification_request"], as_dict=True
		)
		self.assertEqual(supplier.hat_verified, 1)
		self.assertEqual(getdate(supplier.hat_verified_until), getdate(add_years(today(), 1)))
		self.assertEqual(supplier.hat_verification_request, request.name)
		self.assertTrue(any("approved" in s for s in inbox(user, request)))

	def test_one_open_request(self):
		name = f"{PREFIX} Open"
		user = unverified(name)
		frappe.set_user(user)
		verification.start_request(name)
		self.assertRaises(frappe.ValidationError, verification.start_request, name)

	def test_file_rules(self):
		name = f"{PREFIX} Files"
		user = unverified(name)
		frappe.set_user(user)
		request = frappe.get_doc("HATix Verification Request", verification.start_request(name))
		for file in (make_file("scan.png"), make_file("public.pdf", private=0)):
			request.reload()
			request.set("documents", [{"document_type": "Other", "file": file}])
			self.assertRaises(frappe.ValidationError, request.save)
		request.reload()
		request.set("documents", [{"document_type": "Other", "file": make_file("ok.jpeg")}])
		request.save()

	def test_reject_and_send_again(self):
		name = f"{PREFIX} Reject"
		user = unverified(name)
		request = self.apply(name, user)
		frappe.set_user(self.staff)
		self.assertRaises(frappe.ValidationError, request.reject, " ")
		request.reject("The invoice is unreadable")
		self.assertEqual(request.status, "Rejected")
		self.assertFalse(frappe.db.get_value("Supplier", name, "hat_verified"))

		frappe.set_user(user)
		request = frappe.get_doc("HATix Verification Request", request.name)
		self.assertEqual(
			verification.get_status()["request"]["rejection_reason"], "The invoice is unreadable"
		)
		request.documents[1].file = make_file("invoice-2.pdf")
		request.save()
		request.send_for_review()
		self.assertEqual(request.status, "Pending Review")

	def test_revoke(self):
		name = f"{PREFIX} Revoke"
		request = self.approve(self.apply(name, unverified(name)))
		frappe.set_user(self.staff)
		self.assertRaises(frappe.ValidationError, request.revoke, "")
		request.revoke("Many complaints")
		self.assertEqual(request.status, "Revoked")
		self.assertFalse(frappe.db.get_value("Supplier", name, "hat_verified"))

	def test_renewal(self):
		name = f"{PREFIX} Renew"
		user = unverified(name)
		first = self.approve(self.apply(name, user))

		# Too early: renewing opens 30 days before the end date
		frappe.db.set_value("Supplier", name, "hat_verified_until", add_days(today(), 100))
		frappe.set_user(user)
		self.assertFalse(verification.get_status()["can_renew"])
		self.assertRaises(frappe.ValidationError, verification.start_request, name)

		until = add_days(today(), 10)
		frappe.db.set_value("Supplier", name, "hat_verified_until", until)
		self.assertTrue(verification.get_status()["can_renew"])
		renewal = frappe.get_doc("HATix Verification Request", verification.start_request(name))
		self.assertEqual(renewal.request_type, "Renewal")
		self.assertEqual([d.file for d in renewal.documents], [d.file for d in first.documents])
		renewal.send_for_review()
		frappe.set_user("Administrator")
		self.approve(renewal)
		# Renewed before the end: no days are lost
		self.assertEqual(
			getdate(frappe.db.get_value("Supplier", name, "hat_verified_until")), getdate(add_years(until, 1))
		)

	def test_expiry_and_reminders(self):
		frappe.db.set_single_value("HAT Settings", "verification_grace_days", 30)
		names = {k: f"{PREFIX} Expiry {k}" for k in ("remind", "grace", "expired")}
		requests = {k: self.approve(self.apply(n, unverified(n))) for k, n in names.items()}
		ends = {
			"remind": add_days(today(), 30),
			"grace": add_days(today(), -30),
			"expired": add_days(today(), -31),
		}
		for k, n in names.items():
			frappe.db.set_value("Supplier", n, "hat_verified_until", ends[k])

		verification.expire_verifications()

		verified = {k: frappe.db.get_value("Supplier", n, "hat_verified") for k, n in names.items()}
		self.assertEqual(verified, {"remind": 1, "grace": 1, "expired": 0})
		self.assertEqual(
			frappe.db.get_value("HATix Verification Request", requests["expired"].name, "status"), "Expired"
		)
		remind_user = f"{EMAIL}.{frappe.scrub(names['remind'])}@example.com"
		self.assertTrue(any("30 days" in s for s in inbox(remind_user, requests["remind"])))

		# Acceptance 11: with no grace days the badge goes the day after the end date
		frappe.db.set_single_value("HAT Settings", "verification_grace_days", 0)
		frappe.db.set_value("Supplier", names["grace"], "hat_verified_until", add_days(today(), -1))
		verification.expire_verifications()
		self.assertEqual(frappe.db.get_value("Supplier", names["grace"], "hat_verified"), 0)

	def test_badge_cannot_be_ticked_by_hand(self):
		name = f"{PREFIX} Hand"
		unverified(name)
		supplier = frappe.get_doc("Supplier", name)
		supplier.hat_verified = 1
		self.assertRaises(frappe.ValidationError, supplier.save)

	def test_badge_name_from_settings(self):
		old = frappe.db.get_single_value("HAT Settings", "verification_badge_name")
		settings = frappe.get_doc("HAT Settings")
		try:
			settings.verification_badge_name = "Certified by HAT"
			settings.save()
			self.assertEqual(verification.badge_name(), "Certified by HAT")
			self.assertEqual(
				frappe.db.get_value("Custom Field", {"dt": "Supplier", "fieldname": "hat_verified"}, "label"),
				"Certified by HAT",
			)
			boot = {}
			verification.boot(boot)
			self.assertEqual(boot["hat_verification"]["badge"], "Certified by HAT")
		finally:
			# Put the site's own name back, read from the database (not a cached document)
			frappe.db.set_single_value("HAT Settings", "verification_badge_name", old)
			verification.on_settings_update(frappe._dict(verification_badge_name=old))
			frappe.clear_document_cache("HAT Settings", "HAT Settings")

	def test_distributor_search(self):
		"""A distributor finds only their own distributor; Frappe's Supplier search would fail for them
		on the back-office field `disabled`."""
		from frappe.desk.search import search_link

		mine, other = f"{PREFIX} Search Mine", f"{PREFIX} Search Other"
		user = unverified(mine)
		make_distributor(other)
		# Their own distributor is found even when it is disabled in the back office
		frappe.db.set_value("Supplier", mine, "disabled", 1)
		frappe.set_user(user)
		found = search_link("Supplier", PREFIX, query="hat.verification.distributor_query", page_length=50)
		self.assertEqual([r["value"] for r in found], [mine])
		verification.start_request(mine)
		frappe.set_user("Administrator")
		frappe.db.set_value("Supplier", mine, "disabled", 0)
		frappe.set_user(self.staff)
		found = search_link("Supplier", f"{PREFIX} Search", query="hat.verification.distributor_query")
		self.assertEqual({r["value"] for r in found}, {mine, other})

	def test_user_with_several_distributors(self):
		"""A user who represents two distributors finds both, and the dashboard shows each of them."""
		from frappe.desk.search import search_link

		first, second = f"{PREFIX} Several A", f"{PREFIX} Several B"
		user = unverified(first)
		unverified(second)
		if not frappe.db.exists("User Permission", {"user": user, "allow": "Supplier", "for_value": second}):
			frappe.get_doc(
				{"doctype": "User Permission", "user": user, "allow": "Supplier", "for_value": second}
			).insert(ignore_permissions=True)

		frappe.set_user(user)
		found = search_link("Supplier", f"{PREFIX} Several", query="hat.verification.distributor_query")
		self.assertEqual(sorted(r["value"] for r in found), [first, second])
		self.assertEqual([s["distributor"] for s in verification.get_statuses()], [first, second])
		# Each can apply on its own
		verification.start_request(first)
		verification.start_request(second)
		self.assertEqual(
			{s["distributor"]: s["request"]["status"] for s in verification.get_statuses()},
			{first: "Draft", second: "Draft"},
		)

	def test_send_without_documents(self):
		"""Acceptance 3: no documents are required; HAT staff judge them in the review."""
		name = f"{PREFIX} No Documents"
		user = unverified(name)
		frappe.set_user(user)
		request = frappe.get_doc("HATix Verification Request", verification.start_request(name))
		request.send_for_review()
		self.assertEqual(request.status, "Pending Review")
