// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

frappe.ui.form.on("HAT Quote", {
	setup(frm) {
		frm.set_query("distributor", () => ({ filters: { supplier_group: "Distributor" } }));
		frm.set_query("quote_request", () => ({ filters: { status: "Open" } }));
		frm.set_query("listing", "items", (doc, cdt, cdn) =>
			listing_filters(frm, locals[cdt][cdn])
		);
	},

	quote_request: (frm) => fill_lines(frm),
	distributor: (frm) => fill_lines(frm),

	refresh(frm) {
		if (frm.is_new()) return;
		const can_write = frm.perm[0]?.write;
		const status = frm.doc.status;

		if (can_write && status === "Draft") {
			// Save only unsaved changes first: frm.save() on an unchanged form just shows
			// "No changes in document" and its promise never settles, so the submit never ran.
			frm.add_custom_button(__("Submit Quote"), () =>
				(frm.is_dirty() ? frm.save() : Promise.resolve())
					.then(() => frm.call("submit_quote"))
					.then(() => frm.reload_doc())
			);
			frm.change_custom_button_type(__("Submit Quote"), null, "primary");
		}
		if (can_write && ["Draft", "Submitted"].includes(status)) {
			if (frm.doc.items?.length)
				frm.add_custom_button(__("Add Variant"), () => add_variant(frm));
			frm.add_custom_button(
				__("Withdraw"),
				() =>
					frappe.confirm(__("Withdraw this quote?"), () =>
						frm.call("withdraw").then(() => frm.reload_doc())
					),
				__("Actions")
			);
		}

		const deadline = frappe.datetime.str_to_user(frm.doc.quote_deadline);
		const intro = {
			Draft: [
				__("Draft: the client sees your quote once you submit it. Due by {0}.", [
					deadline,
				]),
				"yellow",
			],
			Submitted: [
				__("Submitted. You can still change prices until {0}.", [deadline]),
				"blue",
			],
			Awarded: [__("Awarded: an order was sent to you for the products you won."), "green"],
			"Not Awarded": [__("The client chose other quotes this time."), "gray"],
		}[status];
		if (intro) frm.set_intro(intro[0], intro[1]);
		frm.set_df_property("items", "read_only", ["Draft", "Submitted"].includes(status) ? 0 : 1);
		// a row belongs to a requested product, so extra rows come from Add Variant
		frm.set_df_property("items", "cannot_add_rows", 1);
		// one row per part of the project, from the request
		frm.set_df_property("parts", "cannot_add_rows", 1);
		frm.set_df_property("parts", "cannot_delete_rows", 1);
		frm.set_df_property("parts", "read_only", ["Draft", "Submitted"].includes(status) ? 0 : 1);
		frm.toggle_display(
			"items_section",
			!!frm.doc.items?.length || frm.doc.request_kind !== "Project"
		);
	},
});

// The request's products, priced from the distributor's listings (the server re-syncs on save)
function fill_lines(frm) {
	if (!frm.is_new() || !frm.doc.quote_request) return;
	frappe
		.call("hat.hatix.doctype.hat_quote.hat_quote.get_quote_lines", {
			quote_request: frm.doc.quote_request,
			distributor: frm.doc.distributor,
		})
		.then(({ message }) => {
			frm.clear_table("items");
			message.forEach((line) => frm.add_child("items", line));
			frm.refresh_field("items");
			frm.doc.items.forEach((row) => update_amount(frm, row.doctype, row.name));
		});
}

frappe.ui.form.on("HAT Quote Item", {
	listing(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.listing) return;
		get_offer(row.listing, row.qty).then((offer) => {
			frappe.model.set_value(cdt, cdn, "variant", offer.title);
			if (offer.rate) frappe.model.set_value(cdt, cdn, "rate", offer.rate);
		});
	},
	rate: (frm, cdt, cdn) => update_amount(frm, cdt, cdn),
	can_supply: (frm, cdt, cdn) => update_amount(frm, cdt, cdn),
});

function update_amount(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	frappe.model.set_value(
		cdt,
		cdn,
		"amount",
		row.can_supply ? (row.qty || 0) * (row.rate || 0) : 0
	);
	update_total(frm);
}

function update_total(frm) {
	frm.set_value(
		"total_amount",
		(frm.doc.items || []).reduce(
			(sum, r) => sum + (r.can_supply ? (r.qty || 0) * (r.rate || 0) : 0),
			0
		) + (frm.doc.parts || []).reduce((sum, r) => sum + (r.can_supply ? r.price || 0 : 0), 0)
	);
}

frappe.ui.form.on("HAT Quote Part", {
	price: (frm) => update_total(frm),
	can_supply: (frm) => update_total(frm),
});

// The distributor's published listings that fit a requested product (or its category)
function listing_filters(frm, line) {
	const filters = { distributor: frm.doc.distributor, published: 1 };
	if (line.item) filters.item = line.item;
	else filters.item_group = line.item_group;
	return { filters };
}

function get_offer(listing, qty) {
	return frappe
		.call("hat.hatix.doctype.hat_quote.hat_quote.get_listing_offer", { listing, qty })
		.then(({ message }) => message);
}

// Another variant (brand, pack size…) of a requested product: a listing, or a variant typed in
function add_variant(frm) {
	const lines = [];
	frm.doc.items.forEach((row) => {
		if (!lines.find((l) => l.request_item === row.request_item)) lines.push(row);
	});
	const line_of = (request_item) => lines.find((l) => l.request_item === request_item);
	const dialog = new frappe.ui.Dialog({
		title: __("Add Variant"),
		fields: [
			{
				fieldname: "request_item",
				fieldtype: "Select",
				label: __("Requested Product"),
				reqd: 1,
				options: lines.map((l) => ({
					value: l.request_item,
					label: `${l.description} · ${l.qty} ${__(l.uom || "")}`,
				})),
				default: lines[0]?.request_item,
				change: () => dialog.set_value("listing", ""),
			},
			{
				fieldname: "listing",
				fieldtype: "Link",
				label: __("Listing"),
				options: "HAT Listing",
				description: __(
					"One of your listings of this product; leave empty to type the variant"
				),
				get_query: () => listing_filters(frm, line_of(dialog.get_value("request_item"))),
				change() {
					const listing = dialog.get_value("listing");
					if (!listing) return;
					const line = line_of(dialog.get_value("request_item"));
					get_offer(listing, line.qty).then((offer) => {
						dialog.set_value("variant", offer.title);
						if (offer.rate) dialog.set_value("rate", offer.rate);
					});
				},
			},
			{
				fieldname: "variant",
				fieldtype: "Data",
				label: __("Variant"),
				reqd: 1,
				description: __("Brand, pack size… as the client will see it"),
			},
			{ fieldname: "rate", fieldtype: "Currency", label: __("Rate"), reqd: 1 },
			{ fieldname: "remarks", fieldtype: "Small Text", label: __("Remarks") },
		],
		primary_action_label: __("Add"),
		primary_action(values) {
			const line = line_of(values.request_item);
			const row = frm.add_child("items", {
				request_item: line.request_item,
				item: line.item,
				item_group: line.item_group,
				description: line.description,
				qty: line.qty,
				uom: line.uom,
				listing: values.listing,
				variant: values.variant,
				can_supply: 1,
				rate: values.rate,
				remarks: values.remarks,
			});
			// keep a product's variants together, in the request's order
			const order = lines.map((l) => l.request_item);
			frm.doc.items.sort(
				(a, b) =>
					order.indexOf(a.request_item) - order.indexOf(b.request_item) || a.idx - b.idx
			);
			frm.doc.items.forEach((r, i) => (r.idx = i + 1));
			update_amount(frm, row.doctype, row.name);
			frm.refresh_field("items");
			frm.dirty();
			dialog.hide();
		},
	});
	dialog.show();
}
