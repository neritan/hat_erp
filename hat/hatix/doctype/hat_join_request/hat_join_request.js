// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

frappe.ui.form.on("HAT Join Request", {
	refresh(frm) {
		if (frm.is_new() || frm.doc.status !== "New" || !frm.has_perm("write")) return;

		frm.add_custom_button(__("Approve"), () => {
			const what = frm.doc.join_as === "Client" ? __("client") : __("distributor");
			frappe.confirm(
				__(
					"Create the {0} {1} and a user for {2}? They get an email to set their password.",
					[
						what,
						frappe.utils.escape_html(frm.doc.business_name).bold(),
						frappe.utils.escape_html(frm.doc.email),
					]
				),
				() =>
					frm.call("approve").then(() => {
						frm.reload_doc();
						frappe.show_alert({ message: __("Approved"), indicator: "green" });
					})
			);
		}).addClass("btn-primary");

		frm.add_custom_button(__("Reject"), () => {
			frappe.prompt(
				{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
				({ reason }) => frm.call("reject", { reason }).then(() => frm.reload_doc()),
				__("Reject request"),
				__("Reject")
			);
		});
	},
});
