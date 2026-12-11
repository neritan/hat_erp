"""Hatix commission on order requests without an active partnership (docs/specs/commission.md).

Each line's base rate comes from its product group: the distributor's agreed rate (its Commission
tab), else Hatix Settings' rate for the category, each searched up the product tree, else the
default rate. The order amount's reduction coefficient (from the distributor's own reductions if it
has any, else from Hatix Settings') lowers every line's rate: rate * (1 - coefficient). Rates are fixed once the prices are final (an Order when sent, a Request
for Quotation when quoted); after that only the amounts follow the lines.
"""

import frappe
from frappe import _
from frappe.utils import flt
from frappe.utils.nestedset import get_ancestors_of

DISTRIBUTOR_RATE = "Distributor rate"
CATEGORY_RATE = "Category rate"
DEFAULT_RATE = "Default rate"
LINE_FIELDS = ("commission_base_rate", "commission_source", "commission_rate", "commission_amount")


def is_fixed(order):
	"""Whether the order's prices, and so its commission rates, are final."""
	if order.status == "Draft":
		return False
	return not (order.request_type == "Request for Quotation" and order.status == "Sent")


def set_line_commissions(order):
	"""Set the commission of every line and the order's total, unless a partnership applies."""
	before = order.get_doc_before_save()
	keep = bool(before and is_fixed(before))
	if not keep:
		order.commission_coefficient = get_coefficient(order.distributor, order.total_amount)
	rates = {}
	for line in order.items:
		if not (keep and line.commission_source):
			group = line_group(line)
			if group not in rates:
				rates[group] = get_base_rate(order.distributor, group)
			base, source = rates[group]
			line.commission_base_rate, line.commission_source = base, source
			line.commission_rate = flt(base) * (1 - flt(order.commission_coefficient))
		line.commission_amount = flt(
			flt(line.amount) * flt(line.commission_rate) / 100, line.precision("commission_amount")
		)
	order.commission_amount = sum(flt(line.commission_amount) for line in order.items)


def clear_line_commissions(order):
	order.commission_coefficient = 0
	for line in order.items:
		for field in LINE_FIELDS:
			line.set(field, None)


def line_group(line):
	return line.item_group or (line.item and frappe.db.get_value("Item", line.item, "item_group"))


def get_base_rate(distributor, item_group):
	"""(rate, source) for a product group: the distributor's agreed rate, then Hatix Settings'."""
	groups = [item_group, *get_ancestors_of("Item Group", item_group)] if item_group else []
	for table, parenttype, parent, source in (
		("hat_commission_rates", "Supplier", distributor, DISTRIBUTOR_RATE),
		("category_commissions", "HAT Settings", "HAT Settings", CATEGORY_RATE),
	):
		rows = dict(
			frappe.get_all(
				"HAT Category Commission",
				filters={"parenttype": parenttype, "parent": parent, "parentfield": table},
				fields=["item_group", "commission_rate"],
				as_list=True,
			)
		)
		for group in groups:
			if group in rows:
				return flt(rows[group]), source
	return flt(frappe.db.get_single_value("HAT Settings", "default_commission_rate")), DEFAULT_RATE


def get_coefficient(distributor, total):
	"""The reduction coefficient for an order total: the row with the highest amount not above it,
	from the distributor's own reductions if it has any, else from Hatix Settings."""
	for parenttype, parent, table in (
		("Supplier", distributor, "hat_commission_reductions"),
		("HAT Settings", "HAT Settings", "commission_reductions"),
	):
		rows = frappe.get_all(
			"HAT Commission Reduction",
			filters={"parenttype": parenttype, "parent": parent, "parentfield": table},
			fields=["from_amount", "coefficient"],
			order_by="from_amount desc",
		)
		if rows:
			return next((flt(r.coefficient) for r in rows if flt(total) >= flt(r.from_amount)), 0)
	return 0


def validate_rates(rows, label):
	"""Category rate rows (Hatix Settings or a distributor): one row per category, rate 0-100."""
	seen = set()
	for row in rows:
		if row.item_group in seen:
			frappe.throw(_("{0}: category {1} is listed twice").format(label, frappe.bold(row.item_group)))
		seen.add(row.item_group)
		if not 0 <= flt(row.commission_rate) <= 100:
			frappe.throw(_("{0}: row {1}: the rate must be between 0 and 100").format(label, row.idx))


def validate_reductions(doc, fieldname):
	"""Reduction rows (Hatix Settings or a distributor): amounts once each, coefficient 0 to below 1."""
	rows = doc.get(fieldname) or []
	seen = set()
	for row in rows:
		if flt(row.from_amount) < 0:
			frappe.throw(_("Reductions: row {0}: the amount cannot be negative").format(row.idx))
		if flt(row.from_amount) in seen:
			frappe.throw(_("Reductions: the amount {0} is listed twice").format(row.from_amount))
		seen.add(flt(row.from_amount))
		if not 0 <= flt(row.coefficient) < 1:
			frappe.throw(_("Reductions: row {0}: the coefficient must be from 0 to below 1").format(row.idx))
	rows.sort(key=lambda r: flt(r.from_amount))
	for idx, row in enumerate(rows, start=1):
		row.idx = idx


def validate_settings(doc):
	validate_rates(doc.category_commissions, _("Category Rates"))
	validate_reductions(doc, "commission_reductions")


def validate_distributor(doc, method=None):
	"""Supplier validate: the distributor's agreed rates and reductions."""
	validate_rates(doc.get("hat_commission_rates") or [], _("Commission"))
	validate_reductions(doc, "hat_commission_reductions")
