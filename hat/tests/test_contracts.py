# Copyright (c) 2026, HAT and Contributors
# See license.txt

"""Distributor contracts (HAT-134): templates, signing (uploaded or DocuSign), the terms in force,
dates, and selling only with an active contract. Spec: docs/specs/contracts.md."""

import base64
import hashlib
import hmac
import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, getdate, today

from hat import contracts, docusign
from hat.hatix.doctype.hat_listing import hat_listing as marketplace
from hat.hatix.doctype.hat_quote_request.hat_quote_request import receiving_distributors
from hat.tests.test_cart import make_distributor, make_hotel, make_listing, make_user

PREFIX = "_Test HAT Contracts"
EMAIL = PREFIX.lower().replace(" ", ".")
GROUP = "Ushqime të Thata & Salca"


def make_contract(distributor, start=None, end=None, **values):
	return frappe.get_doc(
		{
			"doctype": "HAT Distributor Contract",
			"distributor": distributor,
			"start_date": start or today(),
			"end_date": end,
			"commission_rates": [{"item_group": GROUP, "commission_rate": 3}],
			"commission_reductions": [{"from_amount": 100000, "coefficient": 0.1}],
			**values,
		}
	).insert(ignore_permissions=True)


def pdf():
	from frappe.utils.pdf import get_pdf

	if not hasattr(pdf, "content"):
		pdf.content = get_pdf("<p>Signed</p>")
	return pdf.content


def upload(contract):
	return contracts.attach(contract, "signed.pdf", pdf())


def sign(contract, signed_on=None):
	contract.mark_signed(upload(contract), signed_on)
	contract.reload()
	return contract


def require(on=True):
	frappe.db.set_single_value("HAT Settings", "require_active_contract", int(on))


class TestContracts(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.hotel = make_hotel(f"{PREFIX} Hotel")
		cls.distributor = make_distributor(f"{PREFIX} Distributor")
		cls.other = make_distributor(f"{PREFIX} Other")
		cls.listing = make_listing(cls.distributor, f"{PREFIX} Pasta", GROUP, 100)
		frappe.db.set_value("HAT Listing", cls.listing, "published", 1)
		cls.client_user = make_user(f"{EMAIL}.client@example.com", "Hotel", cls.hotel)
		cls.distributor_user = make_user(f"{EMAIL}.seller@example.com", "Distributor", cls.distributor)

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.savepoint("hat_contracts_test")
		require(False)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="hat_contracts_test")
		frappe.clear_cache(doctype="HAT Settings")
		super().tearDown()

	# Drafts

	def test_a_draft_gets_a_template_and_a_year(self):
		contract = make_contract(self.distributor)
		self.assertEqual(contract.status, "Draft")
		self.assertEqual(contract.template, "Kontrata e Distributorit (SQ)")
		self.assertEqual(contract.language, "sq")
		self.assertEqual(
			getdate(contract.end_date), getdate(add_days(frappe.utils.add_years(today(), 1), -1))
		)

	def test_only_distributors_get_contracts(self):
		group = f"{PREFIX} Suppliers"
		if not frappe.db.exists("Supplier Group", group):
			# A leaf group of its own: "All Supplier Groups" is a group on a fresh site
			frappe.get_doc({"doctype": "Supplier Group", "supplier_group_name": group, "is_group": 0}).insert(
				ignore_permissions=True
			)
		supplier = frappe.get_doc(
			{"doctype": "Supplier", "supplier_name": f"{PREFIX} Plain", "supplier_group": group}
		).insert(ignore_permissions=True)
		with self.assertRaisesRegex(frappe.ValidationError, "not a distributor"):
			make_contract(supplier.name)

	def test_the_text_fills_the_placeholders(self):
		contract = make_contract(self.distributor)
		text = contracts.render_text(contract)
		self.assertIn(f"{PREFIX} Distributor", text)
		self.assertIn("3%", text)  # the commission table
		self.assertIn("/sig_distributor/", text)
		self.assertIn("/sig_hatix/", text)
		self.assertNotIn("{{", text)

	def test_the_signatures_go_where_the_template_puts_them(self):
		template = frappe.get_doc("HAT Contract Template", "Distributor Contract (EN)")
		template.body = "<p>Terms</p>{{ signatures }}<p>Annex</p>"
		template.save(ignore_permissions=True)
		contract = make_contract(self.distributor, template=template.name)
		text = contracts.render_text(contract)
		self.assertEqual(text.count("/sig_distributor/"), 1)
		self.assertLess(text.index("/sig_distributor/"), text.index("Annex"))

	def test_the_albanian_template_is_hatix_s_marketplace_contract(self):
		body = frappe.db.get_value("HAT Contract Template", "Kontrata e Distributorit (SQ)", "body")
		self.assertIn("Hatix sh.p.k.", body)
		self.assertNotIn("GLADIOLA", body.upper())
		text = contracts.render_text(make_contract(self.distributor))
		self.assertIn(f"Shoqëria <b>{PREFIX} Distributor</b>", text)
		self.assertIn("NENI 20", text)

	def test_the_english_template_is_the_translation(self):
		body = frappe.db.get_value("HAT Contract Template", "Distributor Contract (EN)", "body")
		self.assertIn("Hatix sh.p.k.", body)
		contract = make_contract(self.distributor, template="Distributor Contract (EN)")
		text = contracts.render_text(contract)
		self.assertIn(f"The company <b>{PREFIX} Distributor</b>", text)
		self.assertIn("ARTICLE 20", text)
		self.assertIn("ANNEX NO. 1", text)
		self.assertEqual(text.count("/sig_distributor/"), 1)

	def test_a_template_with_a_broken_placeholder_is_refused(self):
		template = frappe.get_doc("HAT Contract Template", "Distributor Contract (EN)")
		template.body = "<p>{{ distributor </p>"
		with self.assertRaisesRegex(frappe.ValidationError, "error in its placeholders"):
			template.save(ignore_permissions=True)

	def test_the_pdf_is_made(self):
		contract = make_contract(self.distributor)
		self.assertTrue(contracts.make_pdf(contract).startswith(b"%PDF"))

	# Signing outside Hatix

	def test_marking_as_signed_activates_and_applies_the_terms(self):
		contract = sign(make_contract(self.distributor))
		self.assertEqual(contract.status, "Active")
		self.assertTrue(contract.contract_text and contract.contract_pdf and contract.signed_pdf)
		supplier = frappe.get_doc("Supplier", self.distributor)
		self.assertTrue(supplier.hat_contract_active)
		self.assertEqual(supplier.hat_contract, contract.name)
		self.assertEqual(
			[(r.item_group, r.commission_rate) for r in supplier.hat_commission_rates], [(GROUP, 3)]
		)
		self.assertEqual([r.coefficient for r in supplier.hat_commission_reductions], [0.1])

	def test_orders_use_the_contract_terms(self):
		from hat.commission import DISTRIBUTOR_RATE, get_base_rate

		sign(make_contract(self.distributor))
		self.assertEqual(get_base_rate(self.distributor, GROUP), (3, DISTRIBUTOR_RATE))

	def test_terms_from_a_contract_change_only_through_a_contract(self):
		sign(make_contract(self.distributor))
		supplier = frappe.get_doc("Supplier", self.distributor)
		supplier.hat_commission_rates[0].commission_rate = 1
		with self.assertRaisesRegex(frappe.ValidationError, "come from contract"):
			supplier.save(ignore_permissions=True)

	def test_a_contract_starting_later_waits_as_signed(self):
		contract = sign(make_contract(self.distributor, start=add_days(today(), 10)))
		self.assertEqual(contract.status, "Signed")
		self.assertFalse(frappe.db.get_value("Supplier", self.distributor, "hat_contract_active"))
		frappe.db.set_value("HAT Distributor Contract", contract.name, "start_date", today())
		contracts.daily()
		self.assertEqual(frappe.db.get_value("HAT Distributor Contract", contract.name, "status"), "Active")

	def test_a_signed_contract_is_fixed(self):
		contract = sign(make_contract(self.distributor))
		contract.commission_rates[0].commission_rate = 9
		with self.assertRaisesRegex(frappe.ValidationError, "can't be changed"):
			contract.save(ignore_permissions=True)
		contract.reload()
		contract.internal_notes = "Signed at the office"
		contract.save(ignore_permissions=True)

	def test_signed_contracts_may_not_overlap(self):
		sign(make_contract(self.distributor))
		with self.assertRaisesRegex(frappe.ValidationError, "overlap|already has a signed"):
			sign(make_contract(self.distributor))

	def test_a_signing_date_in_the_future_is_refused(self):
		contract = make_contract(self.distributor)
		with self.assertRaisesRegex(frappe.ValidationError, "future"):
			contract.mark_signed(upload(contract), add_days(today(), 2))

	# Dates

	def test_an_ended_contract_expires_and_stops_selling(self):
		contract = sign(
			make_contract(self.distributor, start=add_days(today(), -30), end=add_days(today(), 5))
		)
		frappe.db.set_value("HAT Distributor Contract", contract.name, "end_date", add_days(today(), -1))
		contracts.daily()
		self.assertEqual(frappe.db.get_value("HAT Distributor Contract", contract.name, "status"), "Expired")
		self.assertFalse(frappe.db.get_value("Supplier", self.distributor, "hat_contract_active"))
		# The last terms stay on the distributor
		self.assertEqual(frappe.db.get_value("Supplier", self.distributor, "hat_contract"), contract.name)

	def test_terminating_today_ends_it_now(self):
		contract = sign(make_contract(self.distributor, start=add_days(today(), -30)))
		contract.terminate(today(), "No longer distributes")
		contract.reload()
		self.assertEqual(contract.status, "Terminated")
		self.assertFalse(frappe.db.get_value("Supplier", self.distributor, "hat_contract_active"))

	def test_terminating_later_ends_it_on_that_day(self):
		contract = sign(make_contract(self.distributor, start=add_days(today(), -30)))
		contract.terminate(add_days(today(), 20), "Notice given")
		contract.reload()
		self.assertEqual((contract.status, str(contract.end_date)), ("Active", add_days(today(), 20)))
		frappe.db.set_value("HAT Distributor Contract", contract.name, "end_date", add_days(today(), -1))
		contracts.daily()
		self.assertEqual(
			frappe.db.get_value("HAT Distributor Contract", contract.name, "status"), "Terminated"
		)

	def test_renewing_makes_the_next_draft(self):
		contract = sign(make_contract(self.distributor))
		name = contract.renew()
		new = frappe.get_doc("HAT Distributor Contract", name)
		self.assertEqual(new.status, "Draft")
		self.assertEqual(getdate(new.start_date), getdate(add_days(contract.end_date, 1)))
		self.assertEqual(new.renewed_from, contract.name)
		self.assertEqual([(r.item_group, r.commission_rate) for r in new.commission_rates], [(GROUP, 3)])
		# Not the first contract's documents, signing date or text
		self.assertFalse(new.signed_pdf or new.contract_pdf or new.signed_on or new.contract_text)
		self.assertEqual(contract.renew(), name)  # once

	def test_a_cancelled_renewal_can_be_deleted_but_not_a_signed_contract(self):
		contract = sign(make_contract(self.distributor))
		renewal = frappe.get_doc("HAT Distributor Contract", contract.renew())
		renewal.cancel_contract()
		frappe.delete_doc("HAT Distributor Contract", renewal.name, ignore_permissions=True)
		self.assertIsNone(frappe.db.get_value("HAT Distributor Contract", contract.name, "renewed_by"))
		with self.assertRaisesRegex(frappe.ValidationError, "can't be deleted"):
			frappe.delete_doc("HAT Distributor Contract", contract.name, ignore_permissions=True)

	def test_staff_are_reminded_before_the_end(self):
		contract = sign(
			make_contract(self.distributor, start=add_days(today(), -300), end=add_days(today(), 30))
		)
		with patch.object(contracts, "notify_staff_about") as notify:
			contracts.daily()
		notify.assert_called_once()
		self.assertIn("ends on", notify.call_args[0][1])
		# A signed successor: no reminder
		renewal = frappe.get_doc("HAT Distributor Contract", contract.renew())
		sign(renewal)
		with patch.object(contracts, "notify_staff_about") as notify:
			contracts.daily()
		notify.assert_not_called()

	# Selling only with an active contract

	def visible_to_client(self):
		frappe.set_user(self.client_user)
		try:
			return bool(frappe.get_list("HAT Listing", filters={"name": self.listing}))
		finally:
			frappe.set_user("Administrator")

	def test_with_the_rule_off_nothing_changes(self):
		self.assertTrue(contracts.can_sell(self.distributor))
		self.assertTrue(self.visible_to_client())
		self.assertIn(self.distributor, receiving_distributors([self.distributor]))

	def test_with_the_rule_on_no_contract_means_no_selling(self):
		require()
		self.assertFalse(contracts.can_sell(self.distributor))
		self.assertFalse(self.visible_to_client())
		self.assertNotIn(self.distributor, receiving_distributors([self.distributor]))
		with self.assertRaisesRegex(frappe.ValidationError, "no active contract"):
			contracts.check_can_sell(self.distributor)
		with self.assertRaisesRegex(frappe.ValidationError, "no active contract"):
			marketplace.add_to_order(self.listing, 1, self.hotel)

	def test_with_the_rule_on_no_contract_means_no_quote_can_be_sent(self):
		require()
		quote = frappe.get_doc({"doctype": "HAT Quote", "distributor": self.distributor, "status": "Draft"})
		with self.assertRaisesRegex(frappe.ValidationError, "no active contract"):
			quote.submit_quote()

	def test_with_the_rule_on_an_active_contract_sells(self):
		require()
		sign(make_contract(self.distributor))
		self.assertTrue(contracts.can_sell(self.distributor))
		self.assertTrue(self.visible_to_client())
		self.assertIn(self.distributor, receiving_distributors([self.distributor]))

	def test_the_badge_is_still_needed(self):
		sign(make_contract(self.distributor))
		frappe.db.set_value("Supplier", self.distributor, "hat_verified", 0)
		self.assertFalse(contracts.can_sell(self.distributor))

	# Who sees contracts

	def test_a_distributor_sees_only_its_signed_contracts(self):
		draft = make_contract(self.distributor)
		other = sign(make_contract(self.other))
		frappe.set_user(self.distributor_user)
		try:
			self.assertEqual(frappe.get_list("HAT Distributor Contract", pluck="name"), [])
			self.assertFalse(frappe.has_permission("HAT Distributor Contract", "read", draft.name))
			self.assertFalse(frappe.has_permission("HAT Distributor Contract", "read", other.name))
			self.assertFalse(frappe.has_permission("HAT Distributor Contract", "create"))
		finally:
			frappe.set_user("Administrator")
		sign(draft)
		frappe.set_user(self.distributor_user)
		try:
			self.assertEqual(frappe.get_list("HAT Distributor Contract", pluck="name"), [draft.name])
			doc = frappe.get_doc("HAT Distributor Contract", draft.name)
			self.assertIn("internal_notes", [df.fieldname for df in doc.meta.fields if df.permlevel == 1])
			self.assertNotIn(1, doc.get_permlevel_access("read"))
		finally:
			frappe.set_user("Administrator")

	def test_clients_see_no_contracts(self):
		sign(make_contract(self.distributor))
		frappe.set_user(self.client_user)
		try:
			self.assertFalse(frappe.has_permission("HAT Distributor Contract", "read"))
		finally:
			frappe.set_user("Administrator")

	def test_only_staff_sign(self):
		contract = make_contract(self.distributor)
		frappe.set_user(self.distributor_user)
		try:
			with self.assertRaises(frappe.PermissionError):
				contract.mark_signed("/private/files/x.pdf")
		finally:
			frappe.set_user("Administrator")

	# DocuSign (its API mocked)

	def docusign_on(self):
		settings = frappe.get_doc("HAT Settings")
		settings.update(
			{
				"docusign_enabled": 1,
				"docusign_integration_key": "key",
				"docusign_user_id": "user",
				"docusign_account_id": "account",
				"docusign_private_key": "-----BEGIN RSA PRIVATE KEY----- abc -----END RSA PRIVATE KEY-----",
				"docusign_hatix_signer_name": "Hatix Signer",
				"docusign_hatix_signer_email": "signer@example.com",
			}
		)
		settings.save(ignore_permissions=True)
		frappe.clear_document_cache("HAT Settings", "HAT Settings")

	def test_sending_and_completing_through_docusign(self):
		self.docusign_on()
		contract = make_contract(
			self.distributor, signing_method="DocuSign", signer_name="Ana", signer_email="ana@example.com"
		)
		sent = {}

		class Response:
			def __init__(self, data=None, content=b""):
				self.data, self.content = data, content

			def json(self):
				return self.data

		def call(method, path, **kwargs):
			if method == "POST":
				sent.update(kwargs["json"])
				return Response({"envelopeId": "env-1"})
			if path.endswith("/documents/combined"):
				return Response(content=pdf())
			return Response({"status": "completed", "completedDateTime": f"{today()}T10:00:00Z"})

		with patch.object(docusign, "call", side_effect=call):
			contract.send_for_signature()
			contract.reload()
			self.assertEqual((contract.status, contract.docusign_envelope_id), ("Sent", "env-1"))
			signers = sent["recipients"]["signers"]
			self.assertEqual([s["email"] for s in signers], ["ana@example.com", "signer@example.com"])
			self.assertEqual([s["routingOrder"] for s in signers], ["1", "2"])
			self.assertEqual(signers[0]["tabs"]["signHereTabs"][0]["anchorString"], "/sig_distributor/")
			self.assertEqual(base64.b64decode(sent["documents"][0]["documentBase64"])[:4], b"%PDF")
			contracts.hourly()
		contract.reload()
		self.assertEqual(contract.status, "Active")
		self.assertTrue(contract.signed_pdf)
		self.assertTrue(frappe.db.get_value("Supplier", self.distributor, "hat_contract_active"))

	def test_a_declined_envelope(self):
		self.docusign_on()
		contract = make_contract(
			self.distributor, signing_method="DocuSign", signer_name="Ana", signer_email="ana@example.com"
		)
		contract.db_set({"status": "Sent", "docusign_envelope_id": "env-2"})

		def call(method, path, **kwargs):
			class Response:
				def json(self):
					if path.endswith("/recipients"):
						return {"signers": [{"declinedReason": "Wrong rates"}]}
					return {"status": "declined"}

			return Response()

		with patch.object(docusign, "call", side_effect=call):
			docusign.refresh(frappe.get_doc("HAT Distributor Contract", contract.name))
		contract.reload()
		self.assertEqual((contract.status, contract.status_reason), ("Declined", "Wrong rates"))
		contract.back_to_draft()
		self.assertEqual(contract.status, "Draft")

	def test_sending_without_setup_is_refused(self):
		contract = make_contract(
			self.distributor, signing_method="DocuSign", signer_name="Ana", signer_email="ana@example.com"
		)
		with self.assertRaisesRegex(frappe.ValidationError, "DocuSign is not set up"):
			contract.send_for_signature()
		self.assertEqual(frappe.db.get_value("HAT Distributor Contract", contract.name, "status"), "Draft")

	def test_a_key_pasted_on_one_line_is_rebuilt(self):
		settings = frappe.get_doc("HAT Settings")
		settings.docusign_private_key = (
			"-----BEGIN RSA PRIVATE KEY----- " + "A" * 100 + " -----END RSA PRIVATE KEY-----"
		)
		settings.save(ignore_permissions=True)
		frappe.clear_document_cache("HAT Settings", "HAT Settings")
		key = docusign.private_key().splitlines()
		self.assertEqual(key[0], "-----BEGIN RSA PRIVATE KEY-----")
		self.assertEqual([len(line) for line in key[1:-1]], [64, 36])

	def test_the_webhook_needs_a_valid_signature(self):
		settings = frappe.get_doc("HAT Settings")
		settings.docusign_webhook_secret = "secret"
		settings.save(ignore_permissions=True)
		frappe.clear_document_cache("HAT Settings", "HAT Settings")
		body = json.dumps({"data": {"envelopeId": "nope"}}).encode()
		good = base64.b64encode(hmac.new(b"secret", body, hashlib.sha256).digest()).decode()
		from types import SimpleNamespace

		for signature, allowed in (("bad", False), (good, True)):
			frappe.local.request = SimpleNamespace(get_data=lambda: body)
			try:
				with patch.object(frappe, "get_request_header", return_value=signature):
					if allowed:
						self.assertIn("received", docusign.webhook())
					else:
						with self.assertRaises(frappe.PermissionError):
							docusign.webhook()
			finally:
				del frappe.local.request
