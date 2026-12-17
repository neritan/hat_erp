// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

// Distributor contracts (docs/specs/contracts.md): the staff actions of each status

// Unsaved changes first; saving an unchanged form would not resolve
const save_first = (frm) => (frm.is_dirty() ? frm.save() : Promise.resolve());

frappe.ui.form.on("HAT Distributor Contract", {
	setup(frm) {
		frm.set_query("distributor", () => ({ filters: { supplier_group: "Distributor" } }));
		frm.set_query("template", () => ({ filters: { enabled: 1 } }));
	},

	refresh(frm) {
		const staff = frappe.user.has_role(["HAT Staff", "System Manager"]);
		if (frm.is_new()) return;
		const run = (method, args) =>
			frm
				.call({ method, doc: frm.doc, args, freeze: true })
				.then(({ message }) =>
					typeof message === "string" && message.startsWith("CTR-")
						? frappe.set_route("Form", frm.doctype, message)
						: frm.reload_doc()
				);
		const status = frm.doc.status;

		if (frm.doc.signed_pdf)
			frm.add_custom_button(__("Download Signed PDF"), () =>
				window.open(frm.doc.signed_pdf)
			);
		if (!staff) return;

		if (status === "Draft") {
			frm.add_custom_button(__("Preview PDF"), () =>
				window.open(
					`/api/method/hat.contracts.preview_pdf?name=${encodeURIComponent(
						frm.doc.name
					)}`
				)
			);
			if (frm.doc.signing_method === "DocuSign") {
				frm.add_custom_button(__("Send for Signature"), () =>
					frappe.confirm(
						__(
							"Send the contract to {0} ({1}) through DocuSign? It can't be changed afterwards.",
							[
								frappe.utils.escape_html(frm.doc.signer_name || ""),
								frappe.utils.escape_html(frm.doc.signer_email || ""),
							]
						),
						() => save_first(frm).then(() => run("send_for_signature"))
					)
				).addClass("btn-primary");
			} else {
				frm.add_custom_button(__("Mark as Signed"), () => {
					const d = new frappe.ui.Dialog({
						title: __("Mark as Signed"),
						fields: [
							{
								fieldname: "signed_pdf",
								fieldtype: "Attach",
								label: __("Signed PDF"),
								reqd: 1,
								options: { restrictions: { allowed_file_types: [".pdf"] } },
							},
							{
								fieldname: "signed_on",
								fieldtype: "Date",
								label: __("Signed On"),
								reqd: 1,
								default: frappe.datetime.get_today(),
							},
						],
						primary_action_label: __("Mark as Signed"),
						primary_action: (values) => {
							d.hide();
							save_first(frm).then(() => run("mark_signed", values));
						},
					});
					d.show();
				}).addClass("btn-primary");
			}
			frm.add_custom_button(__("Cancel Contract"), () =>
				frappe.confirm(__("Cancel this draft contract?"), () => run("cancel_contract"))
			);
		}
		if (status === "Sent") {
			frm.add_custom_button(__("Refresh Status"), () => run("refresh_status"));
			frm.add_custom_button(__("Void"), () =>
				frappe.prompt(
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
					({ reason }) => run("void", { reason }),
					__("Void the DocuSign envelope")
				)
			);
		}
		if (["Declined", "Voided"].includes(status))
			frm.add_custom_button(__("Back to Draft"), () => run("back_to_draft"));
		if (["Signed", "Active", "Expired"].includes(status))
			frm.add_custom_button(__("Renew"), () => run("renew")).addClass(
				status === "Expired" ? "btn-primary" : ""
			);
		if (["Signed", "Active"].includes(status))
			frm.add_custom_button(__("Terminate"), () =>
				frappe.prompt(
					[
						{
							fieldname: "termination_date",
							fieldtype: "Date",
							label: __("Termination Date"),
							reqd: 1,
							default: frappe.datetime.get_today(),
						},
						{
							fieldname: "reason",
							fieldtype: "Small Text",
							label: __("Reason"),
							reqd: 1,
						},
					],
					(values) => run("terminate", values),
					__("Terminate the contract"),
					__("Terminate")
				)
			);
	},

	onload(frm) {
		if (!frm.is_new()) return;
		// The same defaults as the server: a year from the start, the default Albanian template
		frm.trigger("start_date");
		if (!frm.doc.template)
			frappe.db
				.get_value(
					"HAT Contract Template",
					{ language: "sq", is_default: 1, enabled: 1 },
					"name"
				)
				.then(({ message }) => message?.name && frm.set_value("template", message.name));
	},

	start_date(frm) {
		if (frm.doc.status === "Draft" && frm.doc.start_date && !frm.doc.end_date)
			frm.set_value(
				"end_date",
				frappe.datetime.add_days(frappe.datetime.add_months(frm.doc.start_date, 12), -1)
			);
	},
});
