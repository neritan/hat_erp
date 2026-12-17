// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

// The placeholders a contract template may use (hat/contracts.py PLACEHOLDERS)
frappe.ui.form.on("HAT Contract Template", {
	refresh(frm) {
		frappe
			.call({ method: "hat.contracts.get_placeholders", type: "GET" })
			.then(({ message }) => {
				const esc = frappe.utils.escape_html;
				const rows = (message || [])
					.map(
						([name, description]) =>
							`<tr><td><code>{{ ${esc(name)} }}</code></td><td>${esc(
								description
							)}</td></tr>`
					)
					.join("");
				frm.get_field("placeholders_html").$wrapper.html(
					`<table class="table table-bordered table-sm"><thead><tr><th>${__(
						"Placeholder"
					)}</th><th>${__(
						"Filled with"
					)}</th></tr></thead><tbody>${rows}</tbody></table>`
				);
			});
	},
});
