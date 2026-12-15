// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

frappe.ui.form.on("HATix Verification Request", {
	setup(frm) {
		// Frappe's own Supplier search reads a field distributors may not see (hat.verification)
		frm.set_query("distributor", () => ({ query: "hat.verification.distributor_query" }));
	},

	onload(frm) {
		// A new request for the distributor the user represents, when there is only one
		if (!frm.is_new() || frm.doc.distributor) return;
		frappe
			.call({
				method: "frappe.desk.search.search_link",
				args: {
					doctype: "Supplier",
					txt: "",
					query: "hat.verification.distributor_query",
				},
			})
			.then(({ message: found }) => {
				if (found?.length === 1 && !frm.doc.distributor)
					frm.set_value("distributor", found[0].value);
			});
	},

	refresh(frm) {
		const badge = hat.verification.badge();
		const staff = frappe.user.has_role(["HAT Staff", "System Manager"]);
		const status = frm.doc.status;

		if (status === "Rejected" && frm.doc.rejection_reason) {
			frm.dashboard.set_headline_alert(
				`${__("Rejected")}: ${frappe.utils.escape_html(frm.doc.rejection_reason)}. ${__(
					"Fix the documents and send it again."
				)}`,
				"red"
			);
		} else if (status === "Pending Review") {
			frm.dashboard.set_headline_alert(
				__("Hatix staff are reviewing this request."),
				"blue"
			);
		}

		if (frm.is_new() || !frm.has_perm("write")) return;

		if (["Draft", "Rejected"].includes(status)) {
			frm.add_custom_button(__("Send for Review"), () =>
				frm.events.save_then(frm, () =>
					frm.call("send_for_review").then(() => {
						frm.reload_doc();
						frappe.show_alert({ message: __("Sent for review"), indicator: "green" });
					})
				)
			).addClass("btn-primary");
		}

		if (!staff) return;
		frm.trigger("render_ratings");

		if (status === "Pending Review") {
			frm.add_custom_button(__("Approve"), () =>
				frappe.confirm(
					__("Give {0} the {1} badge for a year?", [
						frappe.utils
							.escape_html(frm.doc.distributor_name || frm.doc.distributor)
							.bold(),
						badge,
					]),
					() =>
						frm.events.save_then(frm, () =>
							frm.call("approve").then(() => {
								frm.reload_doc();
								frappe.show_alert({ message: __("Approved"), indicator: "green" });
							})
						)
				)
			).addClass("btn-primary");
			frm.add_custom_button(__("Reject"), () =>
				frm.events.ask_reason(frm, "reject", __("Reject request"), __("Reject"))
			);
		}
		if (status === "Approved") {
			frm.add_custom_button(__("Revoke"), () =>
				frm.events.ask_reason(
					frm,
					"revoke",
					__("Revoke the {0} badge", [badge]),
					__("Revoke")
				)
			);
		}
	},

	// Save unsaved changes, then run `action`. Frappe's frm.save() promise never settles when there
	// is nothing to save ("No changes in document") or a mandatory field is empty, so waiting on it
	// left the button spinning forever: use its callback, and skip it when nothing changed.
	save_then(frm, action) {
		if (!frm.is_dirty()) return action();
		frm.save("Save", (r) => {
			if (!r.exc) action();
		});
	},

	ask_reason(frm, method, title, label) {
		frappe.prompt(
			{
				fieldname: "reason",
				fieldtype: "Small Text",
				label: __("Reason"),
				reqd: 1,
				description: __("The distributor sees it."),
			},
			({ reason }) => frm.call(method, { reason }).then(() => frm.reload_doc()),
			title,
			label
		);
	},

	async render_ratings(frm) {
		const field = frm.get_field("ratings_html");
		if (!field) return;
		const { message: r } = await frm.call("ratings");
		const value = (v) => (v == null ? "–" : `${v} / 5`);
		field.$wrapper.html(`
			<div class="row">
				<div class="col-sm-4"><div class="text-muted small">${__("Ratings")}</div><div class="h5">${
			r.count
		}</div></div>
				<div class="col-sm-4"><div class="text-muted small">${__(
					"Average Rating"
				)}</div><div class="h5">${value(r.rating)}</div></div>
				<div class="col-sm-4"><div class="text-muted small">${__("Delivery")}</div><div class="h5">${value(
			r.delivery
		)}</div></div>
			</div>`);
	},
});
