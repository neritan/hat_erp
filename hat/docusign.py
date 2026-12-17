"""Signing distributor contracts through DocuSign (docs/specs/contracts.md).

Server to server with the JWT grant: Hatix acts as the API user set in Hatix Settings, which has
given consent to the integration key once. Plain REST calls, no DocuSign library:

- `send(contract)`: an envelope with the contract PDF and two signers in order, the distributor
  then Hatix, placed on the PDF's /sig_…/ and /date_…/ anchors.
- `refresh(contract)`: asks DocuSign for the envelope's status; when completed, attaches the signed
  PDF and the contract becomes Signed or Active. The hourly job and the Connect webhook call it.
- `void(contract, reason)`.
"""

import base64
import hashlib
import hmac
import time

import frappe
import jwt
import requests
from frappe import _
from frappe.utils import cint, now_datetime

HOSTS = {
	"Demo": "account-d.docusign.com",
	"Production": "account.docusign.com",
}
SCOPES = "signature impersonation"
TIMEOUT = 30
EMAIL = {
	"sq": (
		"Kontrata me Hatix për nënshkrim: {0}",
		"Ju lutemi lexoni dhe nënshkruani kontratën tuaj me Hatix.",
	),
	"en": ("Your contract with Hatix to sign: {0}", "Please read and sign your contract with Hatix."),
}


class DocuSignError(frappe.ValidationError):
	pass


def settings():
	return frappe.get_cached_doc("HAT Settings")


def enabled():
	return bool(cint(frappe.db.get_single_value("HAT Settings", "docusign_enabled")))


def check_ready():
	s = settings()
	missing = [
		_(label)
		for field, label in (
			("docusign_integration_key", "Integration Key"),
			("docusign_user_id", "API User ID"),
			("docusign_account_id", "Account ID"),
			("docusign_hatix_signer_name", "Hatix Signer Name"),
			("docusign_hatix_signer_email", "Hatix Signer Email"),
		)
		if not s.get(field)
	]
	if not s.get_password("docusign_private_key", raise_exception=False):
		missing.append(_("RSA Private Key"))
	if not enabled() or missing:
		frappe.throw(
			_("DocuSign is not set up in Hatix Settings (Contracts tab).")
			+ (" " + _("Missing: {0}").format(", ".join(missing)) if missing else ""),
			title=_("DocuSign not ready"),
		)


def private_key():
	"""The PEM key, rebuilt if its line breaks were lost when pasted into a one-line field."""
	key = (settings().get_password("docusign_private_key") or "").strip()
	if "\n" in key:
		return key
	for kind in ("RSA PRIVATE KEY", "PRIVATE KEY"):
		head, foot = f"-----BEGIN {kind}-----", f"-----END {kind}-----"
		if key.startswith(head) and key.endswith(foot):
			body = "".join(key[len(head) : -len(foot)].split())
			lines = [body[i : i + 64] for i in range(0, len(body), 64)]
			return "\n".join([head, *lines, foot])
	return key


def auth_host():
	return HOSTS.get(settings().docusign_environment or "Demo", HOSTS["Demo"])


def access_token():
	"""A JWT-grant access token, cached until shortly before it expires."""
	cache_key = "hat:docusign:token"
	if token := frappe.cache.get_value(cache_key):
		return token
	s = settings()
	now = int(time.time())
	assertion = jwt.encode(
		{
			"iss": s.docusign_integration_key,
			"sub": s.docusign_user_id,
			"aud": auth_host(),
			"iat": now,
			"exp": now + 3600,
			"scope": SCOPES,
		},
		private_key(),
		algorithm="RS256",
	)
	response = requests.post(
		f"https://{auth_host()}/oauth/token",
		data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion},
		timeout=TIMEOUT,
	)
	if response.status_code != 200:
		error = (
			response.json().get("error")
			if response.headers.get("content-type", "").startswith("application/json")
			else ""
		)
		if error == "consent_required":
			frappe.throw(
				_("DocuSign needs consent once: open {0} as the API user, accept, then try again.").format(
					consent_url()
				),
				DocuSignError,
				title=_("DocuSign consent"),
			)
		raise_error(response)
	data = response.json()
	frappe.cache.set_value(
		cache_key, data["access_token"], expires_in_sec=max(int(data.get("expires_in", 3600)) - 300, 60)
	)
	return data["access_token"]


def consent_url():
	s = settings()
	return (
		f"https://{auth_host()}/oauth/auth?response_type=code&scope={SCOPES.replace(' ', '%20')}"
		f"&client_id={s.docusign_integration_key}&redirect_uri={frappe.utils.get_url()}"
	)


def base_uri():
	"""The account's REST base, from DocuSign's user info (production accounts live on several hosts)."""
	cache_key = "hat:docusign:base_uri"
	if uri := frappe.cache.get_value(cache_key):
		return uri
	response = requests.get(
		f"https://{auth_host()}/oauth/userinfo",
		headers={"Authorization": f"Bearer {access_token()}"},
		timeout=TIMEOUT,
	)
	if response.status_code != 200:
		raise_error(response)
	account_id = settings().docusign_account_id
	accounts = response.json().get("accounts", [])
	account = next((a for a in accounts if a.get("account_id") == account_id), None)
	if not account:
		frappe.throw(_("The API user has no DocuSign account {0}.").format(account_id), DocuSignError)
	uri = f"{account['base_uri']}/restapi/v2.1/accounts/{account_id}"
	frappe.cache.set_value(cache_key, uri, expires_in_sec=6 * 3600)
	return uri


def call(method, path, **kwargs):
	response = requests.request(
		method,
		f"{base_uri()}{path}",
		headers={"Authorization": f"Bearer {access_token()}", "Accept": "application/json"},
		timeout=TIMEOUT,
		**kwargs,
	)
	if response.status_code >= 400:
		raise_error(response)
	return response


def raise_error(response):
	try:
		data = response.json()
		message = data.get("message") or data.get("error_description") or data.get("error") or response.text
	except ValueError:
		message = response.text
	frappe.log_error(
		title="DocuSign",
		message=f"{response.request.method} {response.url}\n{response.status_code} {response.text[:2000]}",
	)
	frappe.throw(
		_("DocuSign refused the request: {0}").format(frappe.utils.escape_html(str(message)[:300])),
		DocuSignError,
	)


def signer(recipient_id, name, email, who):
	return {
		"recipientId": str(recipient_id),
		"routingOrder": str(recipient_id),
		"name": name,
		"email": email,
		"tabs": {
			"signHereTabs": [
				{
					"anchorString": f"/sig_{who}/",
					"anchorUnits": "pixels",
					"anchorYOffset": "-6",
					"anchorIgnoreIfNotPresent": "false",
				}
			],
			"dateSignedTabs": [
				{"anchorString": f"/date_{who}/", "anchorUnits": "pixels", "anchorYOffset": "-4"}
			],
		},
	}


def send(contract, pdf):
	"""Create and send the envelope; returns its ID."""
	check_ready()
	s = settings()
	subject, blurb = EMAIL.get(contract.language or "sq", EMAIL["sq"])
	envelope = {
		"emailSubject": subject.format(contract.distributor_name or contract.distributor)[:100],
		"emailBlurb": blurb,
		"documents": [
			{
				"documentBase64": base64.b64encode(pdf).decode(),
				"name": f"{contract.name}.pdf",
				"fileExtension": "pdf",
				"documentId": "1",
			}
		],
		"recipients": {
			"signers": [
				signer(1, contract.signer_name, contract.signer_email, "distributor"),
				signer(2, s.docusign_hatix_signer_name, s.docusign_hatix_signer_email, "hatix"),
			]
		},
		"customFields": {
			"textCustomFields": [{"name": "hatix_contract", "value": contract.name, "show": "false"}]
		},
		"status": "sent",
	}
	if s.get_password("docusign_webhook_secret", raise_exception=False):
		envelope["eventNotification"] = {
			"url": frappe.utils.get_url("/api/method/hat.docusign.webhook"),
			"requireAcknowledgment": "true",
			"includeHMAC": "true",
			"deliveryMode": "SIM",
			"events": ["envelope-completed", "envelope-declined", "envelope-voided"],
			"eventData": {"version": "restv2.1", "format": "json"},
		}
	return call("POST", "/envelopes", json=envelope).json()["envelopeId"]


def refresh(contract):
	"""Bring the contract in step with its envelope."""
	from hat.contracts import attach, signed

	if contract.status != "Sent" or not contract.docusign_envelope_id:
		return contract.status
	envelope = call("GET", f"/envelopes/{contract.docusign_envelope_id}").json()
	status = envelope.get("status")
	contract.flags.hat_action = True
	contract.docusign_status = status
	if status == "completed":
		pdf = call("GET", f"/envelopes/{contract.docusign_envelope_id}/documents/combined").content
		contract.signed_pdf = attach(contract, f"{contract.name}-signed.pdf", pdf)
		contract.signed_on = (envelope.get("completedDateTime") or "")[:10] or None
		signed(contract)
	elif status in ("declined", "voided"):
		contract.status = "Declined" if status == "declined" else "Voided"
		contract.status_reason = envelope.get("voidedReason") or declined_reason(contract) or ""
		contract.save(ignore_permissions=True)
	else:
		contract.save(ignore_permissions=True)
	return contract.status


def declined_reason(contract):
	recipients = call("GET", f"/envelopes/{contract.docusign_envelope_id}/recipients").json()
	return next(
		(r.get("declinedReason") for r in recipients.get("signers", []) if r.get("declinedReason")),
		None,
	)


def void(contract, reason):
	call(
		"PUT",
		f"/envelopes/{contract.docusign_envelope_id}",
		json={"status": "voided", "voidedReason": reason[:200]},
	)


@frappe.whitelist(allow_guest=True, methods=["POST"])
def webhook():
	"""DocuSign Connect: checks the HMAC signature, then asks DocuSign for the envelope's status
	(the message itself is not trusted)."""
	secret = settings().get_password("docusign_webhook_secret", raise_exception=False)
	body = frappe.request.get_data() or b""
	signature = frappe.get_request_header("X-DocuSign-Signature-1") or ""
	expected = base64.b64encode(hmac.new((secret or "").encode(), body, hashlib.sha256).digest()).decode()
	if not secret or not hmac.compare_digest(signature, expected):
		frappe.throw(_("Not allowed"), frappe.PermissionError)
	data = frappe.parse_json(body.decode() or "{}")
	envelope_id = (data.get("data") or {}).get("envelopeId") or data.get("envelopeId")
	name = envelope_id and frappe.db.get_value(
		"HAT Distributor Contract", {"docusign_envelope_id": envelope_id}
	)
	if name:
		frappe.set_user("Administrator")
		refresh(frappe.get_doc("HAT Distributor Contract", name))
	return {"received": now_datetime().isoformat()}
