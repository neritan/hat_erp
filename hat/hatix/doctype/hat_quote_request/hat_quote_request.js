// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

const QUOTE_REQUEST_API = "hat.hatix.doctype.hat_quote_request.hat_quote_request";
const is_hat_staff = () =>
	frappe.user.has_role("HAT Staff") || frappe.user.has_role("System Manager");

frappe.ui.form.on("HAT Quote Request", {
	setup(frm) {
		frm.set_query("hotel", () => ({ filters: hat.clients.filters() }));
		frm.set_query("item_group", "items", () => ({ filters: { is_group: 0 } }));
		frm.set_query("item_group", "parts", () => ({ filters: { is_group: 0 } }));
		frm.set_query("invited_distributors", () => ({
			query: `${QUOTE_REQUEST_API}.distributor_query`,
			filters: { hotel: frm.doc.hotel },
		}));
		// ERPNext's item search shortens the description in the dropdown (the default shows it whole)
		frm.set_query("item", "items", () => ({
			query: "erpnext.controllers.queries.item_query",
			filters: { disabled: 0, has_variants: 0 },
		}));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		const can_write = frm.perm[0]?.write;
		const status = frm.doc.status;

		render_questions(frm);
		if (can_write && ["Draft", "With Hatix"].includes(status)) {
			frm.add_custom_button(__("Publish"), () =>
				(frm.is_dirty() ? frm.save() : Promise.resolve())
					.then(() => confirm_reach(frm))
					.then((ok) => ok && frm.call("publish").then(() => frm.reload_doc()))
			);
			frm.change_custom_button_type(__("Publish"), null, "primary");
		}
		if (can_write && ["Open", "Closed"].includes(status)) {
			frm.add_custom_button(__("Compare & Award"), () => compare_and_award(frm));
			frm.change_custom_button_type(__("Compare & Award"), null, "primary");
		}
		if (can_write && status === "Open") {
			frm.add_custom_button(
				__("Close"),
				() => frm.call("close").then(() => frm.reload_doc()),
				__("Actions")
			);
		}
		if (can_write && ["Draft", "With Hatix", "Open", "Closed"].includes(status)) {
			frm.add_custom_button(
				__("Cancel Request"),
				() =>
					frappe.confirm(__("Cancel this quote request?"), () =>
						frm.call("cancel_request").then(() => frm.reload_doc())
					),
				__("Actions")
			);
		}
		if (frappe.user.has_role("Distributor") && !is_hat_staff() && status === "Open") {
			frm.add_custom_button(__("Send Quote"), () =>
				frappe
					.call(`${QUOTE_REQUEST_API}.make_quote`, { quote_request: frm.doc.name })
					.then(({ message }) => frappe.set_route("Form", "HAT Quote", message))
			);
			frm.change_custom_button_type(__("Send Quote"), null, "primary");
		}

		const deadline = frappe.datetime.str_to_user(frm.doc.quote_deadline);
		const intro = {
			Draft: [__("Draft: distributors see it once you publish."), "yellow"],
			"With Hatix": [
				__(
					"With Hatix: we are choosing the categories of the parts with you, so the right distributors receive it. Then it is published."
				),
				"blue",
			],
			Open: [
				__("Open for quotes until {0}. Quotes received: {1}.", [
					deadline,
					frm.doc.quote_count || 0,
				]),
				"blue",
			],
			Closed: [
				__("Closed for new quotes. Compare and award the quotes received ({0}).", [
					frm.doc.quote_count || 0,
				]),
				"orange",
			],
			Awarded: [__("Awarded. Orders were sent to the selected distributors."), "green"],
		}[status];
		if (intro) frm.set_intro(intro[0], intro[1]);
	},
});

// Products × submitted quotes; each cell lists a quote's variants and the hotel picks one
// variant per product (cheapest pre-selected)
async function compare_and_award(frm) {
	const { message: data } = await frm.call("get_comparison");
	if (!data.quotes.length) {
		frappe.msgprint(__("No quotes have been submitted yet."));
		return;
	}
	const esc = frappe.utils.escape_html;
	const money = (v) => format_currency(v, "ALL", 0);
	// before the rows: offer_choice uses it
	const offers_of = (line, quote) =>
		data.quotes.find((q) => q.name === quote)?.offers[line.name];
	const header = data.quotes
		.map(
			(q) => `<th class="text-right">
				<a href="/desk/hat-quote/${encodeURIComponent(q.name)}" target="_blank">${esc(
				q.distributor_name
			)}</a>
				<div class="text-muted small">
					${q.rating ? `★ ${(q.rating * 5).toFixed(1)} · ` : ""}${
				q.delivery_days ? __("{0} days", [q.delivery_days]) : ""
			}
				</div></th>`
		)
		.join("");
	const rows = data.lines
		.map((line) => {
			// every variant offered for this product, cheapest first, across all quotes
			const offered = data.quotes.flatMap((q) => q.offers[line.name] || []);
			const best = offered.length
				? offered.reduce((a, b) => (a.rate <= b.rate ? a : b)).name
				: null;
			const cells = data.quotes
				.map((q) => {
					const offers = q.offers[line.name] || [];
					if (!offers.length) return `<td class="text-right text-muted">—</td>`;
					return `<td class="text-right">${offers
						.map((o) => offer_choice(line, o, o.name === best))
						.join("")}</td>`;
				})
				.join("");
			return `<tr>
				<td>${esc(line.description)}<div class="text-muted small">${line.qty} ${esc(
				__(line.uom || "")
			)}</div></td>
				${cells}
				<td class="text-center"><input type="radio" name="${esc(line.name)}" value="" ${
				best ? "" : "checked"
			}></td>
			</tr>`;
		})
		.join("");

	// Project parts: one price per quote and part. A quote that takes the project only as a
	// whole shows its part prices for comparison, without a choice.
	const awardable = (q) => !q.only_whole;
	const part_rows = (data.parts || [])
		.map((part) => {
			const priced = data.quotes.filter((q) => q.part_offers[part.name] && awardable(q));
			const best = priced.length
				? priced.reduce((a, b) =>
						a.part_offers[part.name].price <= b.part_offers[part.name].price ? a : b
				  ).name
				: null;
			const cells = data.quotes
				.map((q) => {
					const offer = q.part_offers[part.name];
					if (!offer) return `<td class="text-right text-muted">—</td>`;
					const included = offer.included
						? `<div class="text-muted small">${esc(offer.included)}</div>`
						: "";
					if (!awardable(q))
						return `<td class="text-right hat-award-off">${money(offer.price)}
							<div class="small">${__("Only as a whole")}</div>${included}</td>`;
					const checked = q.name === best ? "checked" : "";
					return `<td class="text-right">
						<label class="hat-award-cell ${checked ? "hat-award-best" : ""}">
							<input type="radio" class="hat-part" name="part:${esc(part.name)}" value="${esc(
						q.name
					)}" ${checked}>
							${money(offer.price)}${included}
						</label></td>`;
				})
				.join("");
			const amount = part.qty ? ` · ${part.qty} ${esc(__(part.uom || ""))}` : "";
			return `<tr>
				<td><b>${esc(part.title)}</b>${amount}
					<div class="text-muted small">${esc(part.description || "")}</div>
					${part.item_group ? "" : `<div class="small text-warning">${__("No category yet")}</div>`}</td>
				${cells}
				<td class="text-center"><input type="radio" class="hat-part" name="part:${esc(
					part.name
				)}" value="" ${best ? "" : "checked"}></td>
			</tr>`;
		})
		.join("");
	const has_whole = data.quotes.some((q) => q.whole_project_price);
	const whole_row = has_whole
		? `<tr class="hat-whole-row">
			<td><b>${__("Whole project")}</b><div class="text-muted small">${__(
				"Every part to one distributor, at its price for the whole project"
		  )}</div></td>
			${data.quotes
				.map((q) =>
					q.whole_project_price
						? `<td class="text-right"><label class="hat-award-cell">
							<input type="radio" name="whole" value="${esc(q.name)}">
							${money(q.whole_project_price)}</label></td>`
						: `<td class="text-right text-muted">—</td>`
				)
				.join("")}
			<td class="text-center"><input type="radio" name="whole" value="" checked></td>
		</tr>`
		: "";
	const section = (label) =>
		`<tr class="hat-award-section"><th colspan="${data.quotes.length + 2}">${label}</th></tr>`;
	const body =
		data.kind === "Project"
			? section(__("Parts")) +
			  part_rows +
			  whole_row +
			  (data.lines.length ? section(__("Products")) + rows : "")
			: rows;

	function offer_choice(line, offer, is_best) {
		// with several offers, the one that names no variant is the product as requested
		const several = (offers_of(line, offer.quote) || []).length > 1;
		const name = offer.variant
			? offer.listing
				? `<a href="/desk/hat-listing/${encodeURIComponent(
						offer.listing
				  )}" target="_blank" onclick="event.stopPropagation()">${esc(offer.variant)}</a>`
				: esc(offer.variant)
			: several
			? `<span class="text-muted">${__("As requested")}</span>`
			: "";
		return `<label class="hat-award-cell ${is_best ? "hat-award-best" : ""}" ${
			offer.remarks ? `title="${esc(offer.remarks)}"` : ""
		}>
			<input type="radio" name="${esc(line.name)}" value="${esc(offer.name)}" ${
			is_best ? "checked" : ""
		}>
			${money(offer.rate)}
			${name ? `<div class="small">${name}</div>` : ""}
			<div class="text-muted small">${money(offer.rate * line.qty)}</div>
		</label>`;
	}

	const dialog = new frappe.ui.Dialog({
		title: __("Compare quotes: {0}", [frm.doc.title]),
		size: "extra-large",
		fields: [{ fieldname: "grid", fieldtype: "HTML" }],
		primary_action_label: __("Award & Send Orders"),
		primary_action: async () => {
			const awards = {};
			const parts = {};
			let whole = null;
			dialog.$wrapper.find("input[type=radio]:checked").each((_, input) => {
				if (!input.value) return;
				if (input.name === "whole") whole = input.value;
				else if (input.name.startsWith("part:")) parts[input.name.slice(5)] = input.value;
				else awards[input.name] = input.value;
			});
			if (!Object.keys(awards).length && !Object.keys(parts).length && !whole) {
				frappe.msgprint(__("Choose a quote for at least one product or part."));
				return;
			}
			const { message: orders } = await frm.call({
				method: "award",
				doc: frm.doc,
				args: { awards, parts, whole },
				freeze: true,
				freeze_message: __("Sending orders..."),
			});
			dialog.hide();
			frappe.msgprint({
				title: __("Orders sent"),
				indicator: "green",
				message: orders
					.map((o) => `<a href="/desk/hat-order-request/${o}">${o}</a>`)
					.join("<br>"),
			});
			frm.reload_doc();
		},
	});
	dialog.fields_dict.grid.$wrapper.html(`
		<p class="text-muted small">${__(
			"The cheapest offer per product is selected. A distributor may offer several variants of a product; pick the one you want, or 'None' to leave a product out. One order is sent to each selected distributor."
		)}</p>
		<div class="table-responsive">
			<table class="table table-bordered hat-award-table">
				<thead><tr><th>${
					data.kind === "Project" ? __("Part or product") : __("Product")
				}</th>${header}<th class="text-center">${__("None")}</th></tr></thead>
				<tbody>${body}</tbody>
				<tfoot><tr><th>${__("Quote total")}</th>${data.quotes
		.map((q) => `<th class="text-right">${money(q.total_amount)}</th>`)
		.join("")}<th></th></tr></tfoot>
			</table>
		</div>`);
	// awarding the whole project replaces the choices per part
	const $grid = dialog.fields_dict.grid.$wrapper;
	$grid.find("input[name=whole]").on("change", () => {
		const whole = $grid.find("input[name=whole]:checked").val();
		$grid.find("input.hat-part").prop("disabled", !!whole);
	});
	dialog.show();
}

frappe.dom.set_style(`
	.hat-award-table td, .hat-award-table th { vertical-align: middle; }
	.hat-award-cell { display: block; margin: 0; cursor: pointer; font-weight: normal; }
	.hat-award-cell input { margin-right: 4px; }
	.hat-award-cell + .hat-award-cell { margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border-color, #e5e7eb); }
	.hat-qa { padding: 8px 0; border-bottom: 1px solid var(--border-color, #e5e7eb); }
	.hat-qa-answer { margin-top: 4px; padding: 6px 10px; background: var(--subtle-fg, #f8fafc); border-radius: 6px; }
	.hat-qa-answer-btn { margin-top: 4px; }
	.hat-qa-actions { margin-top: 10px; display: flex; gap: 8px; }
	.hat-award-section th { background: var(--subtle-fg, #f8fafc); }
	.hat-award-off { color: var(--text-muted, #6b7280); }
	.hat-award-best { color: var(--green-600, #16a34a); font-weight: 600; }
`);

// Questions and site visits: distributors ask while the request is open, the hotel answers.
// A distributor sees its own questions and the answered questions of others, without their name.
function render_questions(frm) {
	const wrapper = frm.fields_dict.questions_html?.$wrapper;
	if (!wrapper || frm.is_new() || ["Draft", "With Hatix"].includes(frm.doc.status)) return;
	const esc = frappe.utils.escape_html;
	const is_distributor = frappe.user.has_role("Distributor") && !is_hat_staff();
	const can_answer = frm.perm[0]?.write;
	const open = frm.doc.status === "Open";
	frappe
		.call(`${QUOTE_REQUEST_API}.get_questions`, { quote_request: frm.doc.name })
		.then(({ message: questions }) => {
			const items = (questions || [])
				.map((q) => {
					const who = q.distributor_name
						? esc(q.distributor_name)
						: q.own
						? __("You")
						: __("A distributor");
					const kind =
						q.kind === "Site Visit"
							? `<span class="indicator-pill orange">${__("Site Visit")}</span> `
							: "";
					const when = q.preferred_date
						? `<div class="text-muted small">${__("Preferred date: {0}", [
								frappe.datetime.str_to_user(q.preferred_date),
						  ])}</div>`
						: "";
					const answer =
						q.status === "Answered"
							? `<div class="hat-qa-answer">${esc(q.answer).replace(
									/\n/g,
									"<br>"
							  )}</div>`
							: can_answer
							? `<button class="btn btn-xs btn-default hat-qa-answer-btn" data-name="${esc(
									q.name
							  )}">${__("Answer")}</button>`
							: `<div class="text-muted small">${__(
									"Waiting for the client's answer"
							  )}</div>`;
					return `<div class="hat-qa">
						<div>${kind}<b>${who}</b></div>
						<div>${esc(q.question).replace(/\n/g, "<br>")}</div>${when}${answer}
					</div>`;
				})
				.join("");
			const buttons =
				is_distributor && open
					? `<button class="btn btn-sm btn-default hat-qa-ask">${__(
							"Ask a Question"
					  )}</button>
					${
						frm.doc.site_visit && frm.doc.site_visit !== "Not needed"
							? `<button class="btn btn-sm btn-default hat-qa-visit">${__(
									"Ask for a Site Visit"
							  )}</button>`
							: ""
					}`
					: "";
			const visit =
				frm.doc.site_visit === "On a set date" && frm.doc.site_visit_date
					? `<p>${__("Site visit: {0}", [
							frappe.datetime.str_to_user(frm.doc.site_visit_date),
					  ])}</p>`
					: "";
			wrapper.html(
				`${visit}${
					items || `<p class="text-muted">${__("No questions yet.")}</p>`
				}<div class="hat-qa-actions">${buttons}</div>`
			);
			wrapper.find(".hat-qa-ask").on("click", () => ask(frm, "Question"));
			wrapper.find(".hat-qa-visit").on("click", () => ask(frm, "Site Visit"));
			wrapper
				.find(".hat-qa-answer-btn")
				.on("click", (e) => answer(frm, e.currentTarget.dataset.name));
		});
}

function ask(frm, kind) {
	const visit = kind === "Site Visit";
	frappe.prompt(
		[
			{
				fieldname: "question",
				fieldtype: "Small Text",
				label: visit ? __("Message") : __("Question"),
				reqd: 1,
				description: visit
					? __("Who comes, and what you need to see")
					: __(
							"The client's answer is shared with every distributor, without your name"
					  ),
			},
			...(visit
				? [
						{
							fieldname: "preferred_date",
							fieldtype: "Datetime",
							label: __("Preferred Date"),
						},
				  ]
				: []),
		],
		(values) =>
			frappe
				.call(`${QUOTE_REQUEST_API}.ask_question`, {
					quote_request: frm.doc.name,
					kind,
					...values,
				})
				.then(() => render_questions(frm)),
		visit ? __("Ask for a Site Visit") : __("Ask a Question"),
		__("Send")
	);
}

function answer(frm, name) {
	frappe.prompt(
		{ fieldname: "answer", fieldtype: "Small Text", label: __("Answer"), reqd: 1 },
		(values) =>
			frappe
				.call(`${QUOTE_REQUEST_API}.answer_question`, {
					question: name,
					answer: values.answer,
				})
				.then(() => render_questions(frm)),
		__("Answer"),
		__("Send")
	);
}

// Before publishing, say who the request reaches, and which products or parts reach nobody yet
function confirm_reach(frm) {
	return frm.call("get_reach").then(({ message: reach }) => {
		const esc = frappe.utils.escape_html;
		const list = (items) => `<ul>${items.map((i) => `<li>${i}</li>`).join("")}</ul>`;
		let body = `<p>${__("This request reaches {0} distributors.", [
			`<b>${reach.total}</b>`,
		])}</p>`;
		let warn = false;
		if (reach.audience === "Selected") {
			if (reach.not_receiving.length) {
				warn = true;
				body += `<p>${__("These distributors can't receive requests yet:")}</p>${list(
					reach.not_receiving.map(esc)
				)}`;
			}
		} else {
			const nobody = reach.rows.filter((r) => r.category && !r.count);
			const uncategorised = reach.rows.filter((r) => !r.category);
			if (nobody.length) {
				warn = true;
				body += `<p>${__(
					"Nobody on Hatix supplies these yet, so no one will price them:"
				)}</p>${list(
					nobody.map(
						(r) =>
							`${esc(r.label)} <span class="text-muted">· ${esc(r.category)}</span>`
					)
				)}`;
			}
			if (uncategorised.length) {
				body += `<p>${__(
					"These parts have no category: Hatix helps you choose them before the request goes out:"
				)}</p>${list(uncategorised.map((r) => esc(r.label)))}`;
			}
			const reached = reach.rows.filter((r) => r.count);
			if (reached.length) {
				body += `<details><summary class="text-muted">${__(
					"Distributors per product or part"
				)}</summary>${list(reached.map((r) => `${esc(r.label)}: ${r.count}`))}</details>`;
			}
		}
		if (warn)
			body += `<p class="text-muted">${__(
				"You can still publish, choose Selected distributors instead, or ask Hatix to find companies."
			)}</p>`;
		return new Promise((resolve) => {
			const dialog = new frappe.ui.Dialog({
				title: warn ? __("Some of it reaches nobody yet") : __("Publish this request?"),
				indicator: warn ? "orange" : "blue",
				fields: [{ fieldtype: "HTML", fieldname: "body", options: body }],
				primary_action_label: __("Publish"),
				primary_action() {
					dialog.hide();
					resolve(true);
				},
				secondary_action_label: __("Cancel"),
				secondary_action() {
					dialog.hide();
					resolve(false);
				},
			});
			dialog.show();
		});
	});
}
