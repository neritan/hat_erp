"""Distributor contracts (docs/specs/contracts.md): every distributor with agreed commission terms
gets a Draft contract holding a copy of them, to be signed. Require an Active Contract stays off
until HAT staff turn it on, so selling doesn't change."""

import frappe
from frappe.utils import add_days, add_years, today

from hat.setup.contract_templates import create_contract_templates


def execute():
	create_contract_templates()
	template = frappe.db.get_value("HAT Contract Template", {"language": "sq", "is_default": 1})
	with_terms = set(
		frappe.get_all(
			"HAT Category Commission",
			filters={"parenttype": "Supplier", "parentfield": "hat_commission_rates"},
			pluck="parent",
		)
	) | set(
		frappe.get_all(
			"HAT Commission Reduction",
			filters={"parenttype": "Supplier", "parentfield": "hat_commission_reductions"},
			pluck="parent",
		)
	)
	for name in sorted(with_terms):
		if frappe.db.get_value("Supplier", name, "supplier_group") != "Distributor":
			continue
		if frappe.db.exists("HAT Distributor Contract", {"distributor": name}):
			continue
		supplier = frappe.get_doc("Supplier", name)
		contract = frappe.get_doc(
			{
				"doctype": "HAT Distributor Contract",
				"distributor": name,
				"template": template,
				"start_date": today(),
				"end_date": add_days(add_years(today(), 1), -1),
				"signing_method": "Upload signed PDF",
				"commission_rates": [
					{"item_group": r.item_group, "commission_rate": r.commission_rate}
					for r in supplier.get("hat_commission_rates")
				],
				"commission_reductions": [
					{"from_amount": r.from_amount, "coefficient": r.coefficient}
					for r in supplier.get("hat_commission_reductions")
				],
			}
		)
		contract.insert(ignore_permissions=True)
