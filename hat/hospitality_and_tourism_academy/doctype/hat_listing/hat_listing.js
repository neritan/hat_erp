// Copyright (c) 2026, HAT and contributors
// For license information, please see license.txt

frappe.ui.form.on("HAT Listing", {
	setup(frm) {
		// ERPNext variant Items are never listed: variants live on the listing.
		// ERPNext's item search shortens the description in the dropdown (the default shows it whole)
		frm.set_query("item", () => ({
			query: "erpnext.controllers.queries.item_query",
			filters: { disabled: 0, variant_of: ["is", "not set"] },
		}));
		frm.set_query("certification", "certifications", () => ({ filters: { disabled: 0 } }));
		frm.set_query("attribute", "attribute_values", () => ({ filters: { disabled: 0 } }));
		// Table MultiSelect: the query goes on the field itself, not on a grid column
		frm.set_query("dietary_tags", () => ({ filters: { disabled: 0 } }));
		frm.set_query("distributor", () => ({ filters: { supplier_group: "Distributor" } }));
	},

	refresh(frm) {
		load_attribute_options(frm);
		show_discount_status(frm);
		show_profile(frm);
		show_insights(frm);
		if (!frm.doc.item) {
			frm.add_custom_button(__("Create Product"), () => create_product(frm));
		}
		if (frm.is_new() || !frm.doc.published) return;

		if (frm.doc.availability === "Available" && hat.marketplace.can_order()) {
			frm.add_custom_button(__("Add to Cart"), () => hat.marketplace.add_to_order(frm.doc));
			frm.change_custom_button_type(__("Add to Cart"), null, "primary");
		}
		frappe
			.call(
				"hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing.get_price_for_hotel",
				{ listing: frm.doc.name }
			)
			.then(({ message }) => {
				if (message.hotel) {
					frm.set_intro(
						hat.marketplace.price_html(message, undefined, frm.doc.uom),
						"blue"
					);
				}
			});
	},

	// Food listings declare storage and allergens, chemicals a safety data sheet
	async item_group(frm) {
		if (!frm.doc.item_group) return;
		const { message } = await frappe.call({
			method: "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing.get_product_kind_of",
			args: { item_group: frm.doc.item_group },
		});
		frm.set_value("product_kind", message || "");
	},

	async item(frm) {
		// A new product brings its own unit; the distributor can still change it
		if (frm.doc.item) {
			const { message } = await frappe.db.get_value("Item", frm.doc.item, "stock_uom");
			if (message?.stock_uom) frm.set_value("uom", message.stock_uom);
		}
		load_attribute_options(frm);
	},
});

// Profile tab: the listing as hotels see it, read-only and priced for the user's hotel. Hotels never
// open the form (they land on /desk/hat-product/<listing>); distributors and HAT staff get a preview.
async function show_profile(frm) {
	const wrapper = frm.get_field("profile_html").$wrapper;
	if (frm.is_new()) {
		wrapper.html(
			`<div class="text-muted">${__("Save the listing to see its profile.")}</div>`
		);
		return;
	}
	let message;
	try {
		({ message } = await frappe.call({
			method: "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing.get_listing_profile",
			args: { listing: frm.doc.name },
		}));
	} catch {
		wrapper.html(`<div class="text-muted">${__("The profile could not be loaded.")}</div>`);
		return;
	}
	const notes = [
		!frm.doc.published &&
			__("Not published: hotels don't see this listing on the marketplace yet."),
		frm.is_dirty() && __("The profile shows the saved listing. Save to see your changes."),
	].filter(Boolean);
	wrapper
		.html(
			notes.map((n) => `<div class="alert alert-warning small">${n}</div>`).join("") +
				hat.marketplace.listing_profile_html(message.offer, message.distributor, {
					hotel: message.hotel,
					can_add: !!frm.doc.published,
				})
		)
		.off("click.hat-lp")
		.on("click.hat-lp", "[data-lp-add]", () =>
			hat.marketplace.add_to_order(frm.doc, message.hotel || undefined)
		);
}

// Insights tab, for the distributor and Hatix: what is missing for hotels, and the last 30 days
async function show_insights(frm) {
	const hotel = hat.profile.is_only("Hotel");
	frm.toggle_display(["insights_tab", "completeness"], !hotel);
	if (hotel) return;
	const esc = frappe.utils.escape_html;
	const completeness = frm.doc.__onload?.completeness;
	const $checks = frm.get_field("completeness_html").$wrapper;
	if (frm.is_new() || !completeness) {
		$checks.html(`<div class="text-muted">${__("Save the listing to see its score.")}</div>`);
	} else {
		const missing = completeness.checks.filter((c) => !c.done);
		const color =
			completeness.score >= 80 ? "green" : completeness.score >= 50 ? "orange" : "red";
		$checks.html(`
			<div class="hat-ins-score">
				<span class="indicator-pill ${color}">${__("{0}% complete", [completeness.score])}</span>
				<span class="text-muted small">${
					missing.length
						? __("Complete listings come first on the marketplace.")
						: __("Everything hotels look for is there.")
				}</span>
			</div>
			<div class="hat-ins-checks">${completeness.checks
				.map(
					(c) =>
						`<div class="${c.done ? "text-muted" : ""}">${c.done ? "✓" : "○"} ${esc(
							c.label
						)}</div>`
				)
				.join("")}</div>`);
	}
	const $numbers = frm.get_field("insights_html").$wrapper;
	if (frm.is_new()) {
		$numbers.empty();
		return;
	}
	const { message: n } = await frappe.call({
		method: "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing.get_listing_insights",
		args: { listing: frm.doc.name },
	});
	const stat = (label, value, hint) =>
		`<div class="hat-ins-stat" title="${esc(
			hint
		)}"><div class="text-muted small">${label}</div><div class="hat-ins-value">${value}</div></div>`;
	$numbers.html(`
		<div class="hat-ins-stats">
			${stat(__("Views"), format_number(n.views, null, 0), __("Times hotel users opened this listing"))}
			${stat(__("Hotels"), format_number(n.hotels, null, 0), __("Different hotels that viewed it"))}
			${stat(
				__("In carts"),
				format_number(n.carts, null, 0),
				__("Order requests with this listing, sent or not")
			)}
			${stat(__("Orders"), format_number(n.orders, null, 0), __("Order requests sent to you"))}
			${stat(__("Units ordered"), format_number(n.units, null, 0), __("In those orders"))}
			${stat(
				__("Conversion"),
				n.conversion === null ? "–" : `${n.conversion}%`,
				__("Orders for every 100 hotels that viewed it")
			)}
		</div>
		<div class="text-muted small">${__(
			"Views are counted when a hotel opens the listing from the marketplace. Hotel names are not shown."
		)}</div>`);
}

frappe.dom.set_style(`
	.hat-ins-score { display: flex; align-items: center; gap: var(--padding-sm); margin-bottom: var(--margin-sm); }
	.hat-ins-checks { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 2px var(--padding-md); }
	.hat-ins-stats { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); gap: var(--margin-sm); margin-bottom: var(--margin-sm); }
	.hat-ins-stat { border: 1px solid var(--border-color); border-radius: var(--border-radius-lg); padding: var(--padding-sm) var(--padding-md); }
	.hat-ins-value { font-size: var(--text-xl); font-weight: 600; color: var(--heading-color); }
`);

// Whether the saved discount is running now, and how many discounted units are left
function show_discount_status(frm) {
	const wrapper = frm.get_field("discount_status").$wrapper;
	wrapper.empty();
	if (frm.is_new() || !frm.doc.discount_percentage || frm.is_dirty()) return;
	const discount = frm.doc.__onload?.discount;
	const parts = discount
		? [
				__("Running now: {0}% off", [discount.percentage]),
				discount.until && __("until {0}", [frappe.datetime.str_to_user(discount.until)]),
				discount.units_left !== null &&
					__("{0} units left", [format_number(discount.units_left, null, 0)]),
		  ]
		: [__("Not running: it hasn't started yet, it has ended, or all its units are ordered.")];
	wrapper.html(
		`<div class="indicator-pill ${discount ? "green" : "gray"}">${parts
			.filter(Boolean)
			.join(" · ")}</div>`
	);
}

// Values other distributors use for this product, so the same variant is spelled the same way
async function load_attribute_options(frm) {
	const wrapper = frm.get_field("attribute_help").$wrapper;
	wrapper.empty();
	if (!frm.doc.item) return;
	const { message: used } = await frappe.call({
		method: "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing.get_attribute_options",
		args: { item: frm.doc.item, listing: frm.is_new() ? null : frm.doc.name },
	});
	const esc = frappe.utils.escape_html;
	const rows = Object.entries(used || {})
		.map(
			([attribute, values]) =>
				`<tr><td><b>${esc(__(attribute))}</b></td><td>${values
					.map(esc)
					.join(", ")}</td></tr>`
		)
		.join("");
	wrapper.html(
		rows
			? `<div class="text-muted small">${__("Values already used for {0}:", [
					esc(frm.doc.item_name || frm.doc.item),
			  ])}</div>
			<table class="table table-bordered table-sm small">${rows}</table>`
			: `<div class="text-muted small">${__(
					"No variants of {0} yet. Add the attributes that make your offer different, e.g. Type, Weight or Flavour.",
					[esc(frm.doc.item_name || frm.doc.item)]
			  )}</div>`
	);
}

// A product missing from the catalogue: add it (or reuse the one with the same name) and select it
function create_product(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Create Product"),
		fields: [
			{
				fieldname: "item_name",
				fieldtype: "Data",
				label: __("Product Name"),
				reqd: 1,
				description: __(
					"Include brand and pack size, e.g. Birra Tirana 0.33 L, crate of 24"
				),
			},
			{
				fieldname: "item_group",
				fieldtype: "Link",
				label: __("Category"),
				options: "Item Group",
				reqd: 1,
				get_query: () => ({ filters: { is_group: 0 } }),
			},
			{ fieldname: "uom", fieldtype: "Link", label: __("Unit"), options: "UOM", reqd: 1 },
		],
		primary_action_label: __("Create"),
		primary_action: async (values) => {
			const { message: item } = await frappe.call({
				method: "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing.create_product",
				args: values,
				freeze: true,
			});
			dialog.hide();
			frm.set_value("item", item);
		},
	});
	dialog.show();
}
