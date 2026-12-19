"""Orders completed before HAT-99 received everything they ordered: say so on their lines, and give
every order its ordered total."""

import frappe


def execute():
	item = frappe.qb.DocType("HAT Order Request Item")
	order = frappe.qb.DocType("HAT Order Request")
	completed = frappe.qb.from_(order).select(order.name).where(order.status == "Completed")
	(
		frappe.qb.update(item)
		.set(item.received_qty, item.qty)
		.where(item.parenttype == "HAT Order Request")
		.where(item.parent.isin(completed))
	).run()
	frappe.db.sql(
		"""update `tabHAT Order Request` o set ordered_total = (
			select coalesce(sum(i.qty * i.rate), 0) from `tabHAT Order Request Item` i
			where i.parent = o.name and i.parenttype = 'HAT Order Request'
		)"""
	)
