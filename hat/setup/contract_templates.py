"""The contract templates Hatix starts with (docs/specs/contracts.md): the Albanian one from HAT's
draft, and its English translation. A body ending in .html is read
from hat/setup/contract_templates/. Created once; never overwritten."""

import os

import frappe

FOLDER = os.path.join(os.path.dirname(__file__), "contract_templates")

TEMPLATES = {
	# From HAT's draft "Draft_Kontrate_Marketplace_Gladi.docx" (hat_data), with Hatix sh.p.k. as the
	# Operator and the party details, dates and commission filled in from each contract
	"Kontrata e Distributorit (SQ)": ("sq", "kontrata_marketplace_sq.html"),
	# English translation of the Albanian template, same articles and placeholders
	"Distributor Contract (EN)": ("en", "distributor_contract_en.html"),
}


def create_contract_templates():
	for name, (language, body) in TEMPLATES.items():
		if frappe.db.exists("HAT Contract Template", name):
			continue
		body = template_body(body)
		frappe.get_doc(
			{
				"doctype": "HAT Contract Template",
				"template_name": name,
				"language": language,
				"enabled": 1,
				"is_default": 0
				if frappe.db.exists("HAT Contract Template", {"language": language, "is_default": 1})
				else 1,
				"body": body,
			}
		).insert(ignore_permissions=True)


def template_body(body):
	if body.endswith(".html"):
		with open(os.path.join(FOLDER, body), encoding="utf-8") as f:
			return f.read()
	return body
