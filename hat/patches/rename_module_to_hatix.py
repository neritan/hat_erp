"""HAT-92: the module "Hospitality and Tourism Academy" is now "Hatix" (folder hat/hatix).

Frappe can't rename a standard module ("Only Custom Modules can be renamed"), so the new Module Def
is created and everything that points at the old one moves to it: every Link to Module Def
(DocTypes, Pages, Reports, Workspaces, Sidebars, cards, charts...) and the text fields that hold a
module name. Then the old Module Def goes. Runs before the model sync, so the DocTypes already
belong to Hatix when their controllers are loaded from the new folder.
"""

import frappe

OLD, NEW = "Hospitality and Tourism Academy", "Hatix"
# Fields that hold a module name as text, not as a Link
TEXT_FIELDS = (("Workspace Sidebar", "module"), ("Block Module", "module"))


def execute():
	if not frappe.db.exists("Module Def", OLD):
		return
	if not frappe.db.exists("Module Def", NEW):
		# Inserted directly: Module Def.on_update would create a folder and edit modules.txt in
		# developer mode, and both already exist.
		frappe.db.sql(
			"""insert into `tabModule Def` (name, module_name, app_name, custom, creation, modified,
			owner, modified_by, docstatus, idx)
			select %(new)s, %(new)s, app_name, custom, creation, now(), owner, 'Administrator', 0, 0
			from `tabModule Def` where name = %(old)s""",
			{"old": OLD, "new": NEW},
		)

	for doctype, fieldname in links_to_module_def() + list(TEXT_FIELDS):
		if frappe.db.table_exists(doctype) and frappe.db.has_column(doctype, fieldname):
			frappe.db.sql(
				f"update `tab{doctype}` set `{fieldname}` = %s where `{fieldname}` = %s",  # nosemgrep
				(NEW, OLD),
			)

	frappe.db.delete("Module Def", OLD)
	frappe.clear_cache()


def links_to_module_def():
	"""(doctype, fieldname) of every table field that links to Module Def."""
	fields = frappe.get_all(
		"DocField",
		filters={"fieldtype": "Link", "options": "Module Def"},
		fields=["parent", "fieldname"],
	) + frappe.get_all(
		"Custom Field",
		filters={"fieldtype": "Link", "options": "Module Def"},
		fields=["dt as parent", "fieldname"],
	)
	singles = set(frappe.get_all("DocType", filters={"issingle": 1}, pluck="name"))
	return [(f.parent, f.fieldname) for f in fields if f.parent not in singles]
