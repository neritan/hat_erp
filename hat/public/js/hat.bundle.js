// HAT Settings → Theme (hat/theme.py): the Hatix theme's colours, or no Hatix theme at all.
frappe.provide("hat.theme");
hat.theme.apply = (theme) => {
	if (!theme) return;
	document.getElementById("hat-theme")?.remove();
	if (!theme.enabled) {
		document
			.querySelectorAll(
				`link[rel="stylesheet"][href*="${theme.stylesheet.replace(".css", "")}"]`
			)
			.forEach((link) => link.remove());
		return;
	}
	const style = document.createElement("style");
	style.id = "hat-theme";
	style.textContent = theme.css;
	document.head.appendChild(style);
};
hat.theme.apply(frappe.boot?.hat_theme);

// Frappe's shorten_number returns "" for 0 (`!number`), so a currency Number Card with a sum of 0
// shows "L NaN" (e.g. Sales This Month with no orders). Give a real zero back as "0" (HAT-70).
if (frappe.utils?.shorten_number && !frappe.utils.shorten_number.hat_zero_fix) {
	const shorten_number = frappe.utils.shorten_number;
	frappe.utils.shorten_number = function (number, ...args) {
		const result = shorten_number.call(this, number, ...args);
		return result === "" && number !== "" && number != null && Number(number) === 0
			? "0"
			: result;
	};
	frappe.utils.shorten_number.hat_zero_fix = true;
}

// The number of lines in the hotel's cart, as a badge on the sidebar's "Cart" (a dot when the
// sidebar is collapsed). HAT staff have no cart of their own, so the count is 0 and nothing shows.
// Spec: docs/specs/hotel-cart.md ("Cart badge").
frappe.provide("hat.cart_badge");
hat.cart_badge.count = 0;
hat.cart_badge.SELECTOR = 'a.item-anchor[href$="/hat-cart"]';

hat.cart_badge.render = () => {
	document.querySelectorAll(hat.cart_badge.SELECTOR).forEach((anchor) => {
		let badge = anchor.querySelector(".hat-cart-badge");
		if (!hat.cart_badge.count) {
			badge?.remove();
			return;
		}
		if (!badge) {
			badge = document.createElement("span");
			badge.className = "hat-cart-badge";
			anchor.querySelector(".sidebar-item-label")?.after(badge);
		}
		const text = hat.cart_badge.count > 99 ? "99+" : String(hat.cart_badge.count);
		if (badge.textContent !== text) badge.textContent = text;
		badge.title = __("{0} lines in the cart", [hat.cart_badge.count]);
	});
};

hat.cart_badge.refresh = async () => {
	if (!frappe.session.user || frappe.session.user === "Guest") return;
	if (!frappe.model.can_create("HAT Order Request")) return;
	hat.cart_badge.last_refresh = Date.now();
	try {
		const { message } = await frappe.call({
			method: "hat.cart.get_cart_count",
			type: "GET",
			freeze: false,
		});
		hat.cart_badge.count = message || 0;
	} catch {
		return;
	}
	hat.cart_badge.render();
};

$(document).on("hat:cart-count", () => hat.cart_badge.refresh());

// The sidebar is drawn again when the user moves between pages and workspaces: put the badge back,
// and look the count up again at most every 30 seconds (it may have changed elsewhere).
new MutationObserver(() => {
	if (
		hat.cart_badge.count &&
		!document.querySelector(`${hat.cart_badge.SELECTOR} .hat-cart-badge`)
	)
		hat.cart_badge.render();
}).observe(document.body, { childList: true, subtree: true });

frappe.router?.on("change", () => {
	if (Date.now() - (hat.cart_badge.last_refresh || 0) > 30000) hat.cart_badge.refresh();
});

$(() => hat.cart_badge.refresh());

frappe.dom.set_style(`
a.item-anchor[href$="/hat-cart"] { position: relative; }
.hat-cart-badge {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 18px;
	height: 18px;
	margin-left: auto;
	margin-right: 8px;
	padding: 0 5px;
	border-radius: 9px;
	background: var(--hx-start, #4f46e5);
	background-image: linear-gradient(to right, var(--hx-start, #4f46e5), var(--hx-end, #9333ea));
	color: #fff;
	font-size: 11px;
	font-weight: 600;
	line-height: 1;
	font-variant-numeric: tabular-nums;
	flex-shrink: 0;
}
.body-sidebar-container:not(.expanded) .hat-cart-badge {
	position: absolute;
	top: 4px;
	left: 20px;
	min-width: 8px;
	width: 8px;
	height: 8px;
	margin: 0;
	padding: 0;
	font-size: 0;
	box-shadow: 0 0 0 2px var(--sidebar-bg-color, #fff);
}
@media (max-width: 767px) {
	.body-sidebar-container:not(.expanded) .hat-cart-badge {
		position: static;
		width: auto;
		min-width: 18px;
		height: 18px;
		padding: 0 5px;
		font-size: 11px;
		box-shadow: none;
	}
}
`);

// Verified by HATix: the badge's name comes from Hatix Settings (hat/verification.py), and a
// distributor's Hatix dashboard shows where they stand with it: apply, the open request, the end
// date and Renew. Spec: docs/specs/verification.md.
frappe.provide("hat.verification");
hat.verification.badge = () => __(frappe.boot?.hat_verification?.badge || "Verified by HATix");

hat.verification.is_distributor = () =>
	frappe.user.has_role("Distributor") &&
	!frappe.user.has_role(["HAT Staff", "System Manager", "Administrator"]);

hat.verification.on_dashboard = () => {
	const [view, name] = frappe.get_route() || [];
	return view === "Workspaces" && (name || "").toLowerCase() === "hatix";
};

hat.verification.banner_html = (s, several) => {
	const esc = frappe.utils.escape_html;
	const badge = esc(hat.verification.badge());
	const until = s.verified_until ? frappe.datetime.str_to_user(s.verified_until) : "";
	const button = (action, label, primary) =>
		`<button class="btn btn-sm ${
			primary ? "btn-primary" : "btn-default"
		}" data-hat-verification="${action}">${label}</button>`;
	const request = s.request;
	let color = "blue";
	let text;
	let actions = "";
	if (request?.status === "Rejected") {
		color = "red";
		text = __("Your request for the {0} badge was rejected: {1}", [
			badge,
			esc(request.rejection_reason || ""),
		]);
		actions = button("open", __("Edit and send again"), true);
	} else if (request?.status === "Pending Review") {
		text = __("Hatix staff are reviewing your request for the {0} badge.", [badge]);
		actions = button("open", __("Open request"));
	} else if (request) {
		text = __(
			"Your request for the {0} badge is not sent yet. Add your documents and send it for review.",
			[badge]
		);
		actions = button("open", __("Open request"), true);
	} else if (s.verified && s.in_grace) {
		color = "red";
		text = __(
			"Your {0} badge ended on {1}. Renew it now, or your listings will be hidden from clients.",
			[badge, until]
		);
		actions = s.can_apply ? button("start", __("Renew"), true) : "";
	} else if (s.verified && s.can_renew) {
		color = "orange";
		text = __("Your {0} badge ends on {1}.", [badge, until]);
		actions = s.can_apply ? button("start", __("Renew"), true) : "";
	} else if (s.verified) {
		color = "green";
		text = until ? __("{0} until {1}", [badge, until]) : badge;
	} else {
		color = "orange";
		text = __("Get the {0} badge to publish your listings and to be seen by clients.", [
			badge,
		]);
		actions = s.can_apply ? button("start", __("Apply for {0}", [badge]), true) : "";
	}
	return `<div class="hat-verification-banner hat-verification-${color}" data-distributor="${esc(
		s.distributor
	)}">
		<span class="indicator-pill ${color}">${badge}</span>
		${several ? `<b>${esc(s.distributor_name || s.distributor)}</b>` : ""}
		<span class="hat-verification-text">${text}</span>
		<span class="hat-verification-actions">${actions}</span>
	</div>${hat.contracts.banner_html(s.contract)}`;
};

// Distributor contracts (docs/specs/contracts.md): the line under the badge on a distributor's
// dashboard, and the pill on the distributor profile for Hatix staff
frappe.provide("hat.contracts");

hat.contracts.banner_html = (c) => {
	if (!c) return "";
	const date = (d) => frappe.datetime.str_to_user(d);
	const link = (name, label) =>
		`<a class="btn btn-sm btn-default" href="/desk/hat-distributor-contract/${encodeURIComponent(
			name
		)}">${label}</a>`;
	let color = "green";
	let text;
	let action = "";
	if (c.active) {
		color = c.ends_soon ? "orange" : "green";
		text = __("Your contract with Hatix runs until {0}.", [date(c.active.end_date)]);
		action = link(c.active.name, __("See contract"));
	} else if (c.upcoming) {
		color = "blue";
		text = __("Your contract with Hatix starts on {0}.", [date(c.upcoming.start_date)]);
		action = link(c.upcoming.name, __("See contract"));
	} else if (c.required) {
		color = "red";
		text = __(
			"You have no active contract with Hatix: clients don't see your listings until it is signed. Contact Hatix."
		);
	} else {
		return "";
	}
	return `<div class="hat-verification-banner hat-verification-${color}">
		<span class="indicator-pill ${color}">${__("Contract")}</span>
		<span class="hat-verification-text">${text}</span>
		<span class="hat-verification-actions">${action}</span>
	</div>`;
};

hat.contracts.pill = (c) => {
	if (!c) return "";
	const colors = { Active: "green", Signed: "blue", Sent: "blue", Draft: "gray" };
	if (!c.status)
		return `<span class="indicator-pill ${c.required ? "red" : "gray"}">${__(
			"No contract"
		)}</span>`;
	const until =
		c.status === "Active" && c.end_date
			? " " + __("until {0}", [frappe.datetime.str_to_user(c.end_date)])
			: "";
	return `<a class="indicator-pill ${
		colors[c.status] || "gray"
	}" href="/desk/hat-distributor-contract/${encodeURIComponent(c.name)}">${__("Contract")}: ${__(
		c.status
	)}${until}</a>`;
};

hat.verification.render = async () => {
	$(".hat-verification-slot").remove();
	if (!hat.verification.is_distributor() || !hat.verification.on_dashboard()) return;
	// One line per distributor the user represents
	const { message: statuses } = await frappe.call({
		method: "hat.verification.get_statuses",
		type: "GET",
	});
	if (!statuses?.length || !hat.verification.on_dashboard()) return;
	// The workspace is drawn after the route changes: wait for its main section
	for (let i = 0; i < 30 && !$("#page-Workspaces .layout-main-section").length; i++)
		await new Promise((resolve) => setTimeout(resolve, 100));
	const $main = $("#page-Workspaces .layout-main-section");
	$(".hat-verification-slot").remove();
	const several = statuses.length > 1;
	const $slot = $(`<div class="hat-verification-slot"></div>`)
		.html(statuses.map((s) => hat.verification.banner_html(s, several)).join(""))
		.prependTo($main);
	$slot.on("click", "[data-hat-verification]", async (e) => {
		const name = $(e.currentTarget).closest("[data-distributor]").attr("data-distributor");
		const status = statuses.find((s) => s.distributor === name);
		if ($(e.currentTarget).attr("data-hat-verification") === "open") {
			frappe.set_route("Form", "HATix Verification Request", status.request.name);
			return;
		}
		const { message: request } = await frappe.call({
			method: "hat.verification.start_request",
			args: { distributor: status.distributor },
			freeze: true,
		});
		frappe.set_route("Form", "HATix Verification Request", request);
	});
};

frappe.router?.on("change", () => hat.verification.render());
$(() => hat.verification.render());

frappe.dom.set_style(`
.hat-verification-banner { display: flex; flex-wrap: wrap; align-items: center; gap: var(--padding-sm); padding: var(--padding-md); margin-bottom: var(--margin-sm); border: 1px solid var(--border-color); border-radius: var(--border-radius-lg); background: var(--card-bg); }
.hat-verification-slot { margin-bottom: var(--margin-lg); }
.hat-verification-text { flex: 1 1 280px; }
.hat-verification-actions { display: flex; gap: var(--padding-xs); }
.hat-verification-red { border-color: var(--red-300, #fca5a5); }
.hat-verification-orange { border-color: var(--orange-300, #fdba74); }
`);

frappe.provide("hat.marketplace");

const LISTING_API = "hat.hatix.doctype.hat_listing.hat_listing";

// Ask for quantity (and hotel, for HAT staff) and add a listing to the hotel's draft order request.
// `qty` pre-fills the quantity, e.g. from the marketplace's compact list.
hat.marketplace.add_to_order = async (listing, hotel, qty) => {
	const { message: price } = await frappe.call(`${LISTING_API}.get_price_for_hotel`, {
		listing: listing.name,
		hotel,
	});
	const dialog = new frappe.ui.Dialog({
		title: __("Add {0} to Cart", [listing.title]),
		fields: [
			{
				fieldname: "hotel",
				fieldtype: "Link",
				label: __("Client"),
				options: "Customer",
				reqd: 1,
				default: price.hotel,
				hidden: price.hotel ? 1 : 0,
				get_query: () => ({ filters: hat.clients.filters() }),
			},
			{
				fieldname: "qty",
				fieldtype: "Float",
				label: __("Quantity ({0})", [__(listing.uom)]),
				reqd: 1,
				default: qty || listing.minimum_qty || 1,
				description:
					listing.minimum_qty > 1 ? __("Minimum order: {0}", [listing.minimum_qty]) : "",
				onchange: () => {
					if (!price.tiers || !price.tiers.length) return;
					dialog.fields_dict.price.$wrapper.html(
						hat.marketplace.price_html(price, dialog.get_value("qty"), listing.uom)
					);
				},
			},
			{
				fieldname: "price",
				fieldtype: "HTML",
				options: hat.marketplace.price_html(
					price,
					price.tiers && price.tiers.length
						? qty || listing.minimum_qty || 1
						: undefined,
					listing.uom
				),
			},
		],
		primary_action_label: __("Add to Cart"),
		primary_action: async ({ hotel, qty }) => {
			const { message: order } = await frappe.call({
				method: `${LISTING_API}.add_to_order`,
				args: { listing: listing.name, qty, hotel },
				freeze: true,
			});
			dialog.hide();
			frappe.show_alert({
				message: __("Added to the cart ({0}). {1}", [
					`<a href="/desk/hat-order-request/${order}">${order}</a>`,
					`<a href="/desk/hat-cart">${__("View cart")}</a>`,
				]),
				indicator: "green",
			});
			$(document).trigger("hat:cart-count");
			$(document).trigger("hat:cart-updated");
		},
	});
	dialog.show();
};

// Price on Quantity: the range a quantity falls in (the whole quantity gets that range's price)
hat.marketplace.tier_for = (tiers, qty) => {
	let found = tiers[0];
	for (const tier of tiers) {
		if (flt(qty) >= tier.from_qty) found = tier;
	}
	return found;
};

// "1–9", "10–49", "50+" for each range
hat.marketplace.tier_label = (tiers, i) => {
	const next = tiers[i + 1];
	const from = format_number(tiers[i].from_qty, null, 0);
	if (!next) return `${from}+`;
	const to = next.from_qty - 1 >= tiers[i].from_qty ? next.from_qty - 1 : next.from_qty;
	return to === tiers[i].from_qty ? from : `${from}–${format_number(to, null, 0)}`;
};

hat.marketplace.tiers_html = (tiers, uom, qty) => {
	const current = qty === undefined ? null : hat.marketplace.tier_for(tiers, qty);
	const partner = tiers.some((t) => t.rate < t.price);
	const rows = tiers
		.map((tier, i) => {
			const active = current === tier ? ' class="hat-tier-active"' : "";
			const price = partner
				? `<b>${format_currency(
						tier.rate,
						"ALL"
				  )}</b> <s class="text-muted">${format_currency(tier.price, "ALL")}</s>`
				: `<b>${format_currency(tier.rate, "ALL")}</b>`;
			return `<tr${active}><td>${hat.marketplace.tier_label(
				tiers,
				i
			)} ${frappe.utils.escape_html(
				__(uom || "")
			)}</td><td class="text-right">${price}</td></tr>`;
		})
		.join("");
	return `<table class="table table-sm hat-tiers"><thead><tr><th>${__("Quantity")}</th>
		<th class="text-right">${partner ? __("Your partner price / unit") : __("Price / unit")}</th>
		</tr></thead><tbody>${rows}</tbody></table>`;
};

hat.marketplace.price_html = (price, qty, uom) => {
	if (price.rate === null || price.rate === undefined) {
		return `<p class="text-muted">${__(
			"Price on request: the distributor will send you a quote."
		)}</p>`;
	}
	if (price.tiers && price.tiers.length) {
		let html = hat.marketplace.tiers_html(price.tiers, uom, qty);
		if (qty !== undefined && flt(qty) > 0) {
			const rate = hat.marketplace.tier_for(price.tiers, qty).rate;
			html += `<p>${__("{0} × {1} = {2}", [
				format_number(qty),
				`<b>${format_currency(rate, "ALL")}</b>`,
				`<b>${format_currency(rate * flt(qty), "ALL")}</b>`,
			])}</p>`;
		}
		return html;
	}
	const rate = format_currency(price.rate, "ALL");
	if (price.rate < price.public_price) {
		return `<p>${__("Your partner price: {0}", [`<b>${rate}</b>`])}
			<span class="text-muted">(${__("public price {0}", [
				format_currency(price.public_price, "ALL"),
			])})</span></p>`;
	}
	return `<p>${__("Price: {0}", [`<b>${rate}</b>`])}</p>`;
};

hat.marketplace.can_order = () => frappe.model.can_create("HAT Order Request");

// A listing's running discount as a pill, e.g. "10% off · until 31-12-2026 · 120 left"
hat.marketplace.discount_html = (discount) => {
	if (!discount) return "";
	const parts = [
		__("{0}% off", [discount.percentage]),
		discount.until && __("until {0}", [frappe.datetime.str_to_user(discount.until)]),
		discount.units_left !== null &&
			discount.units_left !== undefined &&
			__("{0} left", [format_number(discount.units_left, null, 0)]),
	];
	return `<span class="indicator-pill orange">${parts.filter(Boolean).join(" · ")}</span>`;
};

// Valid certificates as badges; a badge opens the document when there is one
hat.marketplace.certifications_html = (certifications) => {
	if (!certifications?.length) return "";
	const esc = frappe.utils.escape_html;
	const badges = certifications.map((c) => {
		const logo = c.logo ? `<img src="${encodeURI(c.logo)}" alt="">` : "";
		const tick = c.verified
			? ` <span class="hat-cert-verified" title="${__("Verified by Hatix")}">✓</span>`
			: "";
		const title = [
			c.description,
			c.issuer && __("Issued by {0}", [c.issuer]),
			c.certificate_number && __("No. {0}", [c.certificate_number]),
			c.valid_until && __("Valid until {0}", [frappe.datetime.str_to_user(c.valid_until)]),
			c.verified ? __("Verified by Hatix") : __("Declared by the distributor"),
		]
			.filter(Boolean)
			.join("\n");
		const label = `${logo}${esc(c.certification)}${tick}`;
		return c.document
			? `<a class="hat-cert" href="${encodeURI(
					c.document
			  )}" target="_blank" rel="noopener" title="${esc(title)}">${label}</a>`
			: `<span class="hat-cert" title="${esc(title)}">${label}</span>`;
	});
	return `<div class="hat-certs">${badges.join("")}</div>`;
};

// A distributor as hotels see it before ordering (product page, listing profile)
hat.marketplace.distributor_card_html = (d) => {
	const esc = frappe.utils.escape_html;
	const rating = d.hat_average_rating
		? `<span class="hat-pp-rating">★ ${(d.hat_average_rating * 5).toFixed(1)}</span> ${__(
				"from clients"
		  )}`
		: __("No ratings yet");
	const region =
		d.delivers_to_hotel === true
			? `<span class="indicator-pill green">${__("Delivers to your region")}</span>`
			: d.delivers_to_hotel === false
			? `<span class="indicator-pill orange">${__("Not in your region")}</span>`
			: "";
	const contact = [
		d.email_id
			? `<a href="mailto:${esc(d.email_id)}">${frappe.utils.icon("mail", "xs")} ${esc(
					d.email_id
			  )}</a>`
			: "",
		d.mobile_no
			? `<a href="tel:${esc(d.mobile_no)}">${frappe.utils.icon("phone", "xs")} ${esc(
					d.mobile_no
			  )}</a>`
			: "",
		d.website && /^https?:\/\//i.test(d.website)
			? `<a href="${esc(d.website)}" target="_blank" rel="noopener noreferrer">${esc(
					d.website
			  )}</a>`
			: "",
	]
		.filter(Boolean)
		.join("");
	const facts = [
		[__("Rating"), rating],
		[
			__("Delivers to"),
			d.coverage?.length ? d.coverage.map((t) => esc(t)).join(", ") : __("All regions"),
		],
		[
			__("Minimum order value"),
			d.hat_minimum_order ? format_currency(d.hat_minimum_order, "ALL", 0) : __("None"),
		],
	]
		.map(
			([label, value]) =>
				`<div class="hat-pp-fact"><span class="text-muted">${label}</span><span>${value}</span></div>`
		)
		.join("");
	return `
		<div class="hat-pp-card hat-pp-distributor" data-distributor="${esc(d.name)}">
			<div class="hat-pp-distributor-head">
				<b>${esc(d.supplier_name)}</b>
				${
					d.hat_verified
						? `<span class="indicator-pill green">${frappe.utils.escape_html(
								hat.verification.badge()
						  )}</span>`
						: ""
				}
				${region}
			</div>
			${facts}
			${contact ? `<div class="hat-pp-contact">${contact}</div>` : ""}
			<a class="small" href="/desk/hat-distributor/${encodeURIComponent(d.name)}">${__(
		"About this distributor and reviews"
	)}</a>
			<a class="small" href="#" data-distributor-products="${esc(d.name)}">${__(
		"All products from this distributor"
	)}</a>
		</div>`;
};

// "All products from this distributor": the marketplace, filtered on that distributor
$(document).on("click", "[data-distributor-products]", (e) => {
	e.preventDefault();
	frappe.route_options = { distributor: $(e.currentTarget).attr("data-distributor-products") };
	frappe.set_route("hat-marketplace");
});

// Pack, origin, barcode and, for food, storage, shelf life, dietary tags and allergens
hat.marketplace.listing_facts_html = (offer) => {
	const esc = frappe.utils.escape_html;
	const list = (values) => values.map((v) => esc(__(v))).join(", ");
	const rows = [
		offer.pieces_per_unit > 0 && [
			__("Pieces per unit"),
			`${format_number(offer.pieces_per_unit, null, 0)} / ${esc(__(offer.uom || ""))}`,
		],
		offer.country_of_origin && [__("Origin"), esc(__(offer.country_of_origin))],
		offer.barcode && [
			__("Barcode"),
			`<span class="text-monospace">${esc(offer.barcode)}</span>`,
		],
		offer.storage && [__("Storage"), esc(__(offer.storage))],
		offer.shelf_life_days > 0 && [__("Shelf life"), __("{0} days", [offer.shelf_life_days])],
	].filter(Boolean);
	if (offer.product_kind === "Food") {
		if (offer.no_allergens) {
			rows.push([__("Allergens"), __("None of the 14 allergens")]);
		} else if (offer.allergens?.length) {
			rows.push([__("Contains"), `<b>${list(offer.allergens)}</b>`]);
		} else {
			rows.push([
				__("Allergens"),
				`<span class="text-muted">${__("Not declared: ask the distributor")}</span>`,
			]);
		}
		if (offer.may_contain?.length) {
			rows.push([__("May contain traces"), list(offer.may_contain)]);
		}
	}
	const tags = (offer.dietary_tags || [])
		.map((t) => `<span class="indicator-pill green">${esc(__(t))}</span>`)
		.join(" ");
	if (!rows.length && !tags) return "";
	return `${
		tags ? `<div class="hat-pp-pills">${tags}</div>` : ""
	}<div class="hat-lp-facts">${rows
		.map(
			([label, value]) =>
				`<div class="hat-pp-fact"><span class="text-muted">${label}</span><span>${value}</span></div>`
		)
		.join("")}</div>`;
};

// The read-only profile of one listing, as hotels see it, in the look of the product page: the
// listing form's Profile tab and the product page's listing pop-up. `offer` comes from
// get_listing_profile or get_product (priced for the hotel); `distributor` is its distributor
// card. With `can_add`, an "Add to cart" button (data-lp-add) that the caller handles.
// The profile pages of a listing (/desk/hat-product/<listing>) and of a product, i.e. an item
// (/desk/hat-product/<item>): hotels see listings and products only there
hat.marketplace.product_url = (code) => `/desk/hat-product/${encodeURIComponent(code)}`;

// Marketplace › Category › Product; the category opens the marketplace filtered on it
hat.marketplace.breadcrumb_html = (item_group, item, item_name) => {
	const esc = frappe.utils.escape_html;
	const parts = [`<a href="/desk/hat-marketplace">${__("Marketplace")}</a>`];
	if (item_group) {
		parts.push(
			`<a href="/desk/hat-marketplace" data-category="${esc(item_group)}">${esc(
				__(item_group)
			)}</a>`
		);
	}
	if (item) {
		parts.push(`<a href="${hat.marketplace.product_url(item)}">${esc(item_name || item)}</a>`);
	}
	return `<div class="text-muted small hat-pp-breadcrumb">${parts.join(" › ")}</div>`;
};

$(document).on("click", ".hat-pp-breadcrumb [data-category]", (e) => {
	e.preventDefault();
	frappe.route_options = { item_group: $(e.currentTarget).attr("data-category") };
	frappe.set_route("hat-marketplace");
});

hat.marketplace.listing_profile_html = (offer, distributor, { hotel, can_add } = {}) => {
	const esc = frappe.utils.escape_html;
	const seen = new Set();
	const pictures = [{ image: offer.image }, ...(offer.gallery || [])].filter(
		(p) => p.image && !seen.has(p.image) && seen.add(p.image)
	);
	const image = pictures.length
		? `<img src="${encodeURI(pictures[0].image)}" alt="${esc(offer.title)}">`
		: `<span>${esc(frappe.get_abbr(offer.title || ""))}</span>`;
	const thumbs =
		pictures.length > 1
			? `<div class="hat-pp-thumbs">${pictures
					.map(
						(p, i) =>
							`<button type="button" class="hat-pp-thumb${
								i ? "" : " active"
							}" data-lp-image="${esc(encodeURI(p.image))}" title="${esc(
								p.caption || ""
							)}"><img src="${encodeURI(p.image)}" alt="" loading="lazy"></button>`
					)
					.join("")}</div>`
			: "";

	const unit = esc(__(offer.uom || ""));
	let price;
	if (offer.rate === null || offer.rate === undefined) {
		price = `<div class="hat-pp-price text-muted">${__("Price on request")}</div>`;
	} else if (offer.tiers?.length) {
		const lowest = Math.min(...offer.tiers.map((t) => t.rate));
		price = `<div class="hat-pp-price"><span class="hat-pp-from">${__(
			"from"
		)}</span> ${format_currency(
			lowest,
			"ALL",
			0
		)}<span class="hat-pp-unit"> / ${unit}</span></div>
			${hat.marketplace.tiers_html(offer.tiers, offer.uom)}`;
	} else {
		const was =
			offer.rate < offer.price
				? ` <s class="hat-pp-unit">${format_currency(offer.price, "ALL", 0)}</s>`
				: "";
		price = `<div class="hat-pp-price">${format_currency(
			offer.rate,
			"ALL",
			0
		)}<span class="hat-pp-unit"> / ${unit}</span>${was}</div>`;
	}
	const pills = [
		offer.availability === "Available"
			? `<span class="indicator-pill green">${__("In stock")}</span>`
			: `<span class="indicator-pill red">${__("Out of stock")}</span>`,
		offer.best_price ? `<span class="indicator-pill green">${__("Best price")}</span>` : "",
		hat.marketplace.discount_html(offer.discount),
	]
		.filter(Boolean)
		.join(" ");
	const variant = [
		...(offer.brand ? [`${__("Brand")}: ${esc(offer.brand)}`] : []),
		...(offer.attributes || []).map((a) => `${esc(__(a.attribute))}: ${esc(a.value)}`),
	];
	const ordering = [
		esc(offer.name),
		`${__("Unit")}: ${unit}`,
		`${__("Minimum order")}: ${esc(format_number(offer.minimum_qty || 1, null, 0))} ${unit}`,
		offer.lead_time_days && `${__("Lead time")}: ${__("{0} days", [offer.lead_time_days])}`,
	].filter(Boolean);
	const per_piece =
		offer.pieces_per_unit > 1 && offer.rate !== null && offer.rate !== undefined
			? `<div class="text-muted small">${__("{0} pieces per {1} · {2} per piece", [
					format_number(offer.pieces_per_unit, null, 0),
					unit,
					format_currency(
						(offer.tiers?.length
							? Math.min(...offer.tiers.map((t) => t.rate))
							: offer.rate) / offer.pieces_per_unit,
						"ALL",
						2
					),
			  ])}</div>`
			: "";
	const note = hotel ? __("Prices for {0}.", [esc(hotel)]) : __("Public prices.");
	const actions =
		can_add && offer.availability === "Available" && hat.marketplace.can_order()
			? `<div class="hat-pp-actions"><button class="btn btn-primary" data-lp-add="${esc(
					offer.name
			  )}">${__("Add to cart")}</button></div>`
			: "";
	const facts = hat.marketplace.listing_facts_html(offer);
	const documents = [
		[offer.data_sheet, __("Technical data sheet")],
		[offer.safety_data_sheet, __("Safety data sheet")],
	]
		.filter(([url]) => url)
		.map(
			([url, label]) =>
				`<a class="hat-cert" href="${encodeURI(
					url
				)}" target="_blank" rel="noopener">${frappe.utils.icon("file", "xs")} ${label}</a>`
		)
		.join("");
	const block = (label, body) =>
		body
			? `<div class="hat-pp-description"><div class="hat-pp-label">${label}</div>${body}</div>`
			: "";

	return `
		<div class="hat-lp">
			<div class="hat-pp-card hat-pp-summary">
				<div class="hat-pp-photo">
					<div class="hat-pp-photo-main">${image}</div>
					${thumbs}
				</div>
				<div class="hat-pp-info">
					${hat.marketplace.breadcrumb_html(offer.item_group, offer.item, offer.item_name)}
					<h2 class="hat-pp-title">${esc(offer.title)}</h2>
					<div class="text-muted small">${ordering.join(" · ")}</div>
					${variant.length ? `<div class="text-muted small">${variant.join(" · ")}</div>` : ""}
					<div class="hat-pp-pills">${pills}</div>
					${price}
					${per_piece}
					<div class="text-muted small">${note}</div>
					${actions}
					${block(__("Product facts"), facts)}
					${block(__("Certifications"), hat.marketplace.certifications_html(offer.certifications))}
					${block(__("Documents"), documents ? `<div class="hat-certs">${documents}</div>` : "")}
					${block(
						__("Description"),
						offer.description
							? `<div class="hat-pp-text">${offer.description}</div>`
							: ""
					)}
				</div>
			</div>
			${
				distributor
					? `<div class="hat-pp-section">
						<h4>${__("Distributor")}</h4>
						<div class="hat-pp-distributors">${hat.marketplace.distributor_card_html(distributor)}</div>
					</div>`
					: ""
			}
		</div>`;
};

// Gallery thumbnails of a listing profile swap its main picture
$(document).on("click", ".hat-lp [data-lp-image]", (e) => {
	const $thumb = $(e.currentTarget);
	const $lp = $thumb.closest(".hat-lp");
	$lp.find(".hat-pp-photo-main img").attr("src", $thumb.attr("data-lp-image"));
	$lp.find(".hat-pp-thumb").removeClass("active");
	$thumb.addClass("active");
});

frappe.dom.set_style(`
	.hat-certs { display: flex; flex-wrap: wrap; gap: var(--padding-xs); margin-top: var(--padding-xs); }
	.hat-cert {
		display: inline-flex; align-items: center; gap: 4px; padding: 1px 8px; font-size: var(--text-xs);
		border: 1px solid var(--border-color); border-radius: var(--border-radius-full, 999px); color: var(--text-color);
	}
	.hat-cert img { height: 14px; width: auto; }
	a.hat-cert:hover { border-color: var(--gray-500); text-decoration: none; }
	.hat-cert-verified { color: var(--green-600, #16a34a); font-weight: 600; }

	/* Product page and listing profile */
	.hat-pp-card {
		background: var(--card-bg);
		border: 1px solid var(--border-color);
		border-radius: var(--border-radius-lg);
		overflow: hidden;
	}
	.hat-pp-section h4 { margin-bottom: var(--margin-sm); }
	.hat-pp-rating { color: var(--yellow-600, #d97706); }

	.hat-pp-summary { display: grid; grid-template-columns: minmax(220px, 360px) minmax(0, 1fr); }
	.hat-pp-photo {
		background: #fff; display: flex; align-items: center; justify-content: center;
		padding: var(--padding-lg); border-right: 1px solid var(--border-color); min-height: 300px;
		color: var(--text-muted); font-size: 2rem; font-weight: 600;
	}
	.hat-pp-photo { flex-direction: column; gap: var(--padding-sm); }
	.hat-pp-photo-main { display: flex; align-items: center; justify-content: center; flex: 1; }
	.hat-pp-photo img { max-width: 100%; max-height: 340px; object-fit: contain; }
	.hat-pp-thumbs { display: flex; flex-wrap: wrap; justify-content: center; gap: var(--padding-xs); }
	.hat-pp-thumb { width: 52px; height: 52px; padding: 2px; background: #fff; border: 1px solid var(--border-color); border-radius: var(--border-radius); }
	.hat-pp-thumb.active { border-color: var(--primary); }
	.hat-pp-thumb img { width: 100%; height: 100%; object-fit: contain; }
	.hat-pp-info { padding: var(--padding-lg); display: flex; flex-direction: column; gap: var(--padding-xs); }
	.hat-pp-title { margin: 0; font-size: var(--text-2xl); }
	.hat-pp-pills { display: flex; flex-wrap: wrap; gap: var(--padding-xs); margin: var(--margin-xs) 0; }
	.hat-pp-price { font-size: var(--text-2xl); font-weight: 600; color: var(--heading-color); }
	.hat-pp-price.text-muted { font-size: var(--text-lg); color: var(--text-muted); }
	.hat-pp-from, .hat-pp-unit { font-size: var(--text-base); font-weight: 400; color: var(--text-muted); }
	.hat-pp-actions { display: flex; flex-wrap: wrap; gap: var(--padding-sm); margin-top: var(--margin-sm); }
	.hat-pp-description { margin-top: var(--margin-md); padding-top: var(--padding-md); border-top: 1px solid var(--border-color); }
	.hat-pp-label { font-weight: 600; margin-bottom: var(--margin-xs); }
	.hat-pp-text { color: var(--text-color); line-height: 1.6; max-width: 70ch; }


	.hat-pp-distributors { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(300px, 100%), 1fr)); gap: var(--margin-md); }
	.hat-pp-distributor { padding: var(--padding-md); display: flex; flex-direction: column; gap: var(--padding-xs); }
	.hat-pp-distributor-head { display: flex; flex-wrap: wrap; align-items: center; gap: var(--padding-xs); margin-bottom: var(--margin-xs); }
	.hat-pp-fact { display: flex; justify-content: space-between; gap: var(--padding-md); font-size: var(--text-sm); }
	.hat-pp-fact span:last-child { text-align: right; }
	.hat-pp-contact { display: flex; flex-direction: column; gap: 2px; font-size: var(--text-sm); padding-top: var(--padding-xs); border-top: 1px solid var(--border-color); }


	@media (max-width: 768px) {
		.hat-pp-summary { grid-template-columns: 1fr; }
		.hat-pp-photo { border-right: 0; border-bottom: 1px solid var(--border-color); min-height: 200px; }
	}

	.hat-lp { display: flex; flex-direction: column; gap: var(--margin-lg); }
	.hat-lp .hat-tiers { max-width: 360px; }
	.hat-lp-facts { max-width: 420px; display: flex; flex-direction: column; gap: 2px; }
`);

// The profile of one listing in a pop-up (the product page, from the offers table)
hat.marketplace.show_listing_profile = (offer, distributor, hotel) => {
	const dialog = new frappe.ui.Dialog({
		title: offer.title,
		size: "extra-large",
		fields: [{ fieldname: "profile", fieldtype: "HTML" }],
	});
	dialog.fields_dict.profile.$wrapper
		.html(hat.marketplace.listing_profile_html(offer, distributor, { hotel, can_add: true }))
		.on("click", "[data-lp-add]", () => {
			dialog.hide();
			hat.marketplace.add_to_order(offer, hotel);
		})
		.on("click", "a", (e) => {
			// Links leave the pop-up
			if (!$(e.currentTarget).is("[data-lp-add]")) dialog.hide();
		});
	dialog.show();
};

frappe.dom.set_style(`
	.hat-tiers { margin-bottom: var(--margin-sm); }
	.hat-tiers td, .hat-tiers th { padding: 2px 6px; }
	.hat-tiers .hat-tier-active td { background: var(--bg-green); }
`);

// Add a product to the hotel's draft quote request, which all matching distributors see once published
hat.marketplace.request_quotes = (product, hotel) => {
	const dialog = new frappe.ui.Dialog({
		title: __("Request quotes: {0}", [product.item_name]),
		fields: [
			{
				fieldname: "hotel",
				fieldtype: "Link",
				label: __("Client"),
				options: "Customer",
				reqd: 1,
				default: hotel,
				hidden: hotel ? 1 : 0,
				get_query: () => ({ filters: hat.clients.filters() }),
			},
			{ fieldname: "qty", fieldtype: "Float", label: __("Quantity"), reqd: 1, default: 1 },
		],
		primary_action_label: __("Add to Quote Request"),
		primary_action: async ({ hotel, qty }) => {
			const { message: request } = await frappe.call({
				method: "hat.hatix.doctype.hat_quote_request.hat_quote_request.add_to_quote_request",
				args: { item: product.name, qty, hotel },
				freeze: true,
			});
			dialog.hide();
			frappe.show_alert({
				message: __("Added to {0}. Publish it when your list is ready.", [
					`<a href="/desk/hat-quote-request/${request}">${request}</a>`,
				]),
				indicator: "green",
			});
		},
	});
	dialog.show();
};

// Sidebar header: "Hatix" on the first line, "Marketplace" under it. The sidebar is named "Hatix"
// (in Frappe 17 its name is the shell in desk URLs, /desk/hatix/...), so the second line is set
// here. Frappe 16 already draws a second line, the app title "Hatix Marketplace", which is
// replaced; Frappe 17 draws none, so one is added in Frappe's own header-subtitle style.
if (frappe.ui.SidebarHeader) {
	const HATIX_SIDEBAR = "Hatix";
	// Frappe 17 names the sidebar on screen in sidebar_data.name, Frappe 16 in sidebar_title.
	const is_hatix = (sidebar) =>
		[sidebar?.sidebar_data?.name, sidebar?.sidebar_title].includes(HATIX_SIDEBAR);
	const show_marketplace_line = (header) => {
		const $container = header.wrapper?.find(".title-container");
		if (!$container?.length) return;
		$container.find(".hat-header-subtitle").remove();
		if (!is_hatix(header.sidebar)) return;
		const $own = $container.find(".header-subtitle");
		if ($own.length) {
			$own.text(__("Marketplace"));
		} else {
			$("<div class='header-subtitle hat-header-subtitle'></div>")
				.text(__("Marketplace"))
				.appendTo($container);
		}
	};
	for (const method of ["make", "refresh"]) {
		const original = frappe.ui.SidebarHeader.prototype[method];
		if (!original) continue;
		frappe.ui.SidebarHeader.prototype[method] = function (...args) {
			const result = original.apply(this, args);
			show_marketplace_line(this);
			return result;
		};
	}
}

// Review dialog: a hotel rates one completed order, or reviews a distributor overall (no order).
// Opens the hotel's existing review when there is one, so saving edits it instead of adding another.
frappe.provide("hat.reviews");

hat.reviews.open = async ({ distributor, order_request, hotel, on_saved } = {}) => {
	const { message: review } = await frappe.call("hat.reviews.get_review", {
		distributor,
		order_request: order_request || null,
		hotel: hotel || null,
	});
	const dialog = new frappe.ui.Dialog({
		title: order_request
			? __("Rate order {0}", [order_request])
			: __("Review {0}", [review.distributor_name || review.distributor]),
		fields: [
			{
				fieldname: "rating",
				fieldtype: "Rating",
				label: __("Overall"),
				reqd: 1,
				default: review.rating || 0,
			},
			{ fieldtype: "Section Break" },
			{
				fieldname: "quality",
				fieldtype: "Rating",
				label: __("Product quality"),
				default: review.quality || 0,
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: "delivery",
				fieldtype: "Rating",
				label: __("Delivery"),
				default: review.delivery || 0,
			},
			{ fieldtype: "Column Break" },
			{
				fieldname: "communication",
				fieldtype: "Rating",
				label: __("Communication"),
				default: review.communication || 0,
			},
			{ fieldtype: "Section Break" },
			{
				fieldname: "comment",
				fieldtype: "Small Text",
				label: __("Comment"),
				default: review.comment || "",
			},
		],
		primary_action_label: review.name ? __("Update review") : __("Save review"),
		primary_action: async (values) => {
			if (!values.rating) {
				frappe.msgprint(__("Give at least one star"));
				return;
			}
			await frappe.call("hat.reviews.save_review", {
				...values,
				distributor: review.distributor,
				order_request: order_request || null,
				hotel: review.hotel,
			});
			dialog.hide();
			frappe.show_alert({ message: __("Thank you for your review"), indicator: "green" });
			on_saved?.();
		},
	});
	dialog.show();
};

// Completed order requests: the hotel rates the order from the form.
frappe.ui.form.on("HAT Order Request", {
	refresh(frm) {
		if (
			frm.doc.status !== "Completed" ||
			frm.is_new() ||
			!frappe.model.can_create("HAT Distributor Rating")
		) {
			return;
		}
		frm.add_custom_button(__("Rate this order"), () =>
			hat.reviews.open({
				distributor: frm.doc.distributor,
				order_request: frm.doc.name,
				hotel: frm.doc.hotel,
			})
		);
	},
});

// User form: a hotel or distributor user belongs to one structure, chosen here (see hat/users.py).
// HAT staff and System Managers work across all of them and get no structure.
frappe.provide("hat.users");

hat.users.STRUCTURE_ROLES = ["Hotel", "Distributor"];
hat.users.FULL_DESK_ROLES = ["Administrator", "System Manager", "HAT Staff"];

// Whether `doc` (a User) needs a structure; with `role`, whether it needs that one.
hat.users.needs_structure = (doc, role) => {
	const roles = (doc.roles || []).map((r) => r.role);
	if (roles.some((r) => hat.users.FULL_DESK_ROLES.includes(r))) return false;
	const held = hat.users.STRUCTURE_ROLES.filter((r) => roles.includes(r));
	return role ? held.includes(role) : held.length > 0;
};

frappe.ui.form.on("User", {
	setup(frm) {
		frm.set_query("hat_hotel", () => ({ filters: hat.clients.filters() }));
		frm.set_query("hat_distributor", () => ({ filters: { supplier_group: "Distributor" } }));
	},
	refresh(frm) {
		// Ticking a role updates doc.roles; show or hide the structure fields right away.
		$(frm.fields_dict.roles_html?.wrapper)
			.off("change.hat-structure")
			.on("change.hat-structure", "input[type=checkbox]", () =>
				setTimeout(() => frm.layout.refresh_dependency())
			);
	},
});

// Read-only profile pages: hotels see a distributor (hat-distributor), distributors see a hotel
// (hat-hotel). Shared pieces and styles, in the look of the product page.
frappe.provide("hat.profile");

hat.profile.STAFF_ROLES = ["HAT Staff", "System Manager", "Administrator"];
hat.profile.is_only = (role) =>
	frappe.user.has_role(role) && !hat.profile.STAFF_ROLES.some((r) => frappe.user.has_role(r));

// A Rating value (0–1) as stars out of 5
hat.profile.stars = (value, count) => {
	if (!value) return `<span class="text-muted">${__("No ratings yet")}</span>`;
	const suffix =
		count === undefined
			? ""
			: ` <span class="text-muted small">(${
					count === 1 ? __("1 rating") : __("{0} ratings", [count])
			  })</span>`;
	return `<span class="hat-profile-stars">★ ${(value * 5).toFixed(1)}</span>${suffix}`;
};

hat.profile.facts = (rows) =>
	rows
		.map(
			([label, value]) =>
				`<div class="hat-profile-fact"><span class="text-muted">${label}</span><span>${value}</span></div>`
		)
		.join("");

hat.profile.stat = (label, value) =>
	`<div class="hat-profile-stat"><div class="text-muted small">${label}</div><div class="hat-profile-stat-value">${value}</div></div>`;

hat.profile.contact = (doc) => {
	const esc = frappe.utils.escape_html;
	const links = [
		doc.email_id
			? `<a href="mailto:${esc(doc.email_id)}">${frappe.utils.icon("mail", "xs")} ${esc(
					doc.email_id
			  )}</a>`
			: "",
		doc.mobile_no
			? `<a href="tel:${esc(doc.mobile_no)}">${frappe.utils.icon("phone", "xs")} ${esc(
					doc.mobile_no
			  )}</a>`
			: "",
		doc.website && /^https?:\/\//i.test(doc.website)
			? `<a href="${esc(doc.website)}" target="_blank" rel="noopener noreferrer">${esc(
					doc.website
			  )}</a>`
			: "",
	].filter(Boolean);
	return links.length ? `<div class="hat-profile-contact">${links.join("")}</div>` : "";
};

hat.profile.status_color = (status) =>
	({
		Completed: "green",
		Delivered: "green",
		Accepted: "blue",
		Sent: "orange",
		Quoted: "orange",
		Rejected: "red",
		Cancelled: "red",
	}[status] || "gray");

// Hotels open a distributor, and distributors a hotel, as the read-only page instead of the form.
// Hotels also open listings and products (items) only as their profiles; their lists stay, and a
// row opens the profile (docs/specs/hotel-navigation.md).
const HOTEL_PROFILES = ["HAT Listing", "Item"];
hat.profile.redirect_for = (route) => {
	const [view, doctype, name] = route || [];
	// Hotels and distributors have no desktop or other workspaces: /desk, the logo and any other
	// workspace open Hatix (docs/specs/hotel-navigation.md).
	if (
		hat.profile.stays_in_hatix() &&
		(!view || view === "desktop" || (view === "Workspaces" && route.at(-1) !== HATIX_SIDEBAR))
	)
		return [HATIX_SIDEBAR.toLowerCase()];
	const hotel = hat.profile.is_only("Hotel") && !frappe.user.has_role("Distributor");
	const distributor = hat.profile.is_only("Distributor") && !frappe.user.has_role("Hotel");
	if (view !== "Form" || !name || name.startsWith("new-")) return null;
	if (hotel && HOTEL_PROFILES.includes(doctype)) return ["hat-product", name];
	if (hotel && doctype === "Supplier") return ["hat-distributor", name];
	if (distributor && doctype === "Customer") return ["hat-hotel", name];
	return null;
};

// Hotels and distributors work only in the Hatix workspace. Frappe 16 picks the sidebar from the
// page opened (a workspace that links to it, a remembered choice, or the page's module), so opening
// a product profile, a notification or a hotel would switch to another workspace. For them it
// always stays on Hatix. Frappe 17 keeps the workspace in the URL (/desk/hatix/...) instead and has
// no `resolve_sidebar`, so it is left alone there.
const HATIX_SIDEBAR = "Hatix";
hat.profile.stays_in_hatix = () =>
	["Hotel", "Distributor"].some((role) => frappe.user.has_role(role)) &&
	!hat.profile.STAFF_ROLES.some((role) => frappe.user.has_role(role));
const Sidebar = frappe.ui.Sidebar;
if (Sidebar?.prototype.resolve_sidebar && Sidebar.prototype.set_workspace_sidebar) {
	const set_workspace_sidebar = Sidebar.prototype.set_workspace_sidebar;
	Sidebar.prototype.set_workspace_sidebar = function (...args) {
		const hatix = frappe.boot.workspace_sidebar_item?.[HATIX_SIDEBAR.toLowerCase()];
		if (!hatix || !hat.profile.stays_in_hatix())
			return set_workspace_sidebar.apply(this, args);
		if (this.sidebar_title !== HATIX_SIDEBAR) this.setup(HATIX_SIDEBAR);
		this.set_active_workspace_item?.();
	};
}

// Checked before the desk renders the route: redirecting after the form started loading would let
// the form paint over the page. The history entry is replaced, so Back skips the form.
if (frappe.router?.render) {
	const render = frappe.router.render;
	frappe.router.render = function () {
		const target = frappe.boot?.user && hat.profile.redirect_for(this.current_route);
		if (!target) return render.call(this);
		frappe.route_flags.replace_route = true;
		frappe.set_route(...target);
	};
}

// Read-only hotel and distributor views, shared by the hat-hotel / hat-distributor pages and the
// "Hotel Profile" / "Distributor Profile" tabs of the Customer / Supplier forms.
hat.profile.HotelView = class HotelView {
	constructor($body) {
		this.$body = $body;
	}

	// Renders the hotel; returns its data, or null when it cannot be shown.
	async load(name) {
		this.$body.html(`<div class="text-muted hat-profile-loading">${__("Loading…")}</div>`);
		try {
			const { message } = await frappe.call({
				method: "hat.hatix.page.hat_hotel.hat_hotel.get_hotel",
				args: { hotel: name },
			});
			this.data = message;
		} catch {
			this.$body.html(
				`<div class="text-muted hat-profile-loading">${__(
					"This client is not available."
				)}</div>`
			);
			return null;
		}
		this.$body.html(
			[this.header_html(), this.dealings_html(), this.quote_requests_html()].join("")
		);
		return this.data;
	}

	header_html() {
		const esc = frappe.utils.escape_html;
		const h = this.data.hotel;
		const logo = h.image
			? `<img src="${encodeURI(h.image)}" alt="${esc(h.customer_name)}">`
			: `<span>${esc(frappe.get_abbr(h.customer_name))}</span>`;
		const stars = h.hat_star_rating ? "★".repeat(parseInt(h.hat_star_rating)) : "";
		const place = [h.hat_city, h.territory].filter(Boolean).map(esc).join(", ");
		const map =
			h.hat_latitude && h.hat_longitude
				? `<a href="https://www.openstreetmap.org/?mlat=${h.hat_latitude}&mlon=${
						h.hat_longitude
				  }#map=16/${h.hat_latitude}/${
						h.hat_longitude
				  }" target="_blank" rel="noopener noreferrer">${frappe.utils.icon(
						"map-pin",
						"xs"
				  )} ${__("Show on map")}</a>`
				: "";
		const has = (flag) => hat.clients.has(h, flag);
		const facts = [
			[__("Sector"), h.hat_client_sector ? esc(__(h.hat_client_sector)) : "–"],
			[__("Type"), h.hat_hotel_type ? esc(__(h.hat_hotel_type)) : "–"],
			has("has_stars_rooms") && [
				__("Stars"),
				stars ? `<span class="hat-profile-stars">${stars}</span>` : "–",
			],
			has("has_stars_rooms") && [__("Rooms"), h.hat_number_of_rooms || "–"],
			has("has_seats") && [__("Seats"), h.hat_seats || "–"],
			[__("Region"), h.territory ? esc(h.territory) : "–"],
		].filter(Boolean);
		return `
			<div class="hat-profile-card hat-profile-head">
				<div class="hat-profile-logo">${logo}</div>
				<div class="hat-profile-info">
					<h2 class="hat-profile-title">${esc(h.customer_name)} ${
			stars ? `<span class="hat-profile-stars">${stars}</span>` : ""
		}</h2>
					<div class="text-muted">${place}</div>
					${
						h.primary_address
							? `<div class="hat-profile-text hat-profile-address">${esc(
									h.primary_address.replace(/<br\s*\/?>/gi, "\n")
							  )}</div>`
							: ""
					}
					${map ? `<div class="small">${map}</div>` : ""}
				</div>
				<div class="hat-profile-side">
					${hat.profile.facts(facts)}
					${hat.profile.contact(h)}
				</div>
			</div>`;
	}

	dealings_html() {
		const esc = frappe.utils.escape_html;
		const d = this.data.dealings;
		const rows = d.recent
			.map(
				(o) => `
				<tr>
					<td><a href="/desk/hat-order-request/${encodeURIComponent(o.name)}">${esc(o.name)}</a></td>
					<td>${frappe.datetime.str_to_user(o.transaction_date)}</td>
					<td>${esc(o.distributor_name || "")}</td>
					<td><span class="indicator-pill ${hat.profile.status_color(o.status)}">${esc(
					__(o.status)
				)}</span></td>
					<td class="text-right">${format_currency(o.total_amount, "ALL", 0)}</td>
				</tr>`
			)
			.join("");
		return `
			<div class="hat-profile-section">
				<h4>${__("Order requests")}</h4>
				<div class="hat-profile-card hat-profile-stats">
					${hat.profile.stat(__("Order requests"), d.orders)}
					${hat.profile.stat(__("Open"), d.open)}
					${hat.profile.stat(__("Completed"), d.completed)}
					${hat.profile.stat(__("Ordered"), format_currency(d.ordered, "ALL", 0))}
					${hat.profile.stat(
						__("Last request"),
						d.last_order ? frappe.datetime.str_to_user(d.last_order) : "–"
					)}
				</div>
				${
					rows
						? `<div class="hat-profile-card hat-profile-table-wrap">
							<table class="table hat-profile-table">
								<thead><tr>
									<th>${__("Order Request")}</th><th>${__("Date")}</th><th>${__("Distributor")}</th>
									<th>${__("Status")}</th><th class="text-right">${__("Total")}</th>
								</tr></thead>
								<tbody>${rows}</tbody>
							</table>
						</div>`
						: ""
				}
			</div>`;
	}

	quote_requests_html() {
		const esc = frappe.utils.escape_html;
		const requests = this.data.open_quote_requests;
		if (!requests.length) return "";
		const rows = requests
			.map(
				(r) => `
				<tr>
					<td><a href="/desk/hat-quote-request/${encodeURIComponent(r.name)}">${esc(
					r.title || r.name
				)}</a></td>
					<td>${r.quote_deadline ? frappe.datetime.str_to_user(r.quote_deadline) : "–"}</td>
					<td>${r.required_by ? frappe.datetime.str_to_user(r.required_by) : "–"}</td>
				</tr>`
			)
			.join("");
		return `
			<div class="hat-profile-section">
				<h4>${__("Open quote requests")}</h4>
				<div class="hat-profile-card hat-profile-table-wrap">
					<table class="table hat-profile-table">
						<thead><tr><th>${__("Request")}</th><th>${__("Quotes due by")}</th><th>${__(
			"Needed by"
		)}</th></tr></thead>
						<tbody>${rows}</tbody>
					</table>
				</div>
			</div>`;
	}
};

hat.profile.DistributorView = class DistributorView {
	constructor($body) {
		this.$body = $body;
		this.$body.on("click", "[data-review]", () =>
			hat.reviews.open({
				distributor: this.name,
				hotel: this.data.hotel,
				on_saved: () => this.load(this.name),
			})
		);
		this.$body.on("click", "[data-rate-order]", (e) =>
			hat.reviews.open({
				distributor: this.name,
				order_request: $(e.currentTarget).attr("data-rate-order"),
				hotel: this.data.hotel,
				on_saved: () => this.load(this.name),
			})
		);
		this.$body.on("click", "[data-products]", (e) => {
			e.preventDefault();
			frappe.route_options = { distributor: this.name };
			frappe.set_route("hat-marketplace");
		});
	}

	// Renders the distributor; returns its data, or null when it cannot be shown.
	async load(name) {
		this.name = name;
		this.$body.html(`<div class="text-muted hat-profile-loading">${__("Loading…")}</div>`);
		try {
			const { message } = await frappe.call({
				method: "hat.hatix.page.hat_distributor.hat_distributor.get_distributor",
				args: { distributor: name },
			});
			this.data = message;
		} catch {
			this.$body.html(
				`<div class="text-muted hat-profile-loading">${__(
					"This distributor is not available."
				)} <a href="/desk/hat-marketplace">${__("Back to the Marketplace")}</a></div>`
			);
			return null;
		}
		this.$body.html(
			[
				this.header_html(),
				this.with_hotel_html(),
				this.products_html(),
				this.reviews_html(),
			].join("")
		);
		return this.data;
	}

	header_html() {
		const esc = frappe.utils.escape_html;
		const d = this.data.distributor;
		const scores = this.data.scores;
		const logo = d.image
			? `<img src="${encodeURI(d.image)}" alt="${esc(d.supplier_name)}">`
			: `<span>${esc(frappe.get_abbr(d.supplier_name))}</span>`;
		const pills = [
			d.hat_verified
				? `<span class="indicator-pill green">${frappe.utils.escape_html(
						hat.verification.badge()
				  )}</span>`
				: "",
			hat.contracts.pill(d.contract),
			d.delivers_to_hotel === true
				? `<span class="indicator-pill green">${__("Delivers to your region")}</span>`
				: d.delivers_to_hotel === false
				? `<span class="indicator-pill orange">${__("Not in your region")}</span>`
				: "",
		].join(" ");
		const own_review = this.data.with_hotel?.review;
		const actions = [
			`<button class="btn btn-default" data-products>${__("See products")}</button>`,
			this.data.can_review
				? `<button class="btn btn-primary" data-review>${
						own_review ? __("Edit your review") : __("Write a review")
				  }</button>`
				: "",
		].join("");
		const facts = [
			[__("Rating"), hat.profile.stars(scores.rating, scores.count)],
			[
				__("Delivers to"),
				d.coverage.length ? d.coverage.map((t) => esc(t)).join(", ") : __("All regions"),
			],
			[
				__("Serves"),
				d.sectors?.length
					? d.sectors.map((s) => esc(__(s))).join(", ")
					: __("All sectors"),
			],
			[
				__("Minimum order value"),
				d.hat_minimum_order ? format_currency(d.hat_minimum_order, "ALL", 0) : __("None"),
			],
			[__("Product quality"), hat.profile.stars(scores.quality)],
			[__("Delivery"), hat.profile.stars(scores.delivery)],
			[__("Communication"), hat.profile.stars(scores.communication)],
		];
		const contact = hat.profile.contact(d);
		return `
			<div class="hat-profile-card hat-profile-head">
				<div class="hat-profile-logo">${logo}</div>
				<div class="hat-profile-info">
					<h2 class="hat-profile-title">${esc(d.supplier_name)}</h2>
					<div class="hat-profile-pills">${pills}</div>
					${
						d.categories.length
							? `<div class="hat-profile-tags">${d.categories
									.map((c) => `<span class="hat-profile-tag">${esc(c)}</span>`)
									.join("")}</div>`
							: ""
					}
					${d.supplier_details ? `<div class="hat-profile-text">${esc(d.supplier_details)}</div>` : ""}
					<div class="hat-profile-actions">${actions}</div>
				</div>
				<div class="hat-profile-side">
					${hat.profile.facts(facts)}
					${contact}
				</div>
			</div>`;
	}

	with_hotel_html() {
		const w = this.data.with_hotel;
		if (!w) return "";
		const esc = frappe.utils.escape_html;
		const to_rate = w.to_rate.length
			? `<div class="hat-profile-rate">
				<span class="text-muted small">${__("Completed orders to rate")}:</span>
				${w.to_rate
					.map(
						(o) =>
							`<button class="btn btn-xs btn-default" data-rate-order="${esc(
								o
							)}">★ ${esc(o)}</button>`
					)
					.join(" ")}
			</div>`
			: "";
		return `
			<div class="hat-profile-section">
				<h4>${__("With your business")}</h4>
				<div class="hat-profile-card hat-profile-stats">
					${hat.profile.stat(__("Order requests"), w.orders)}
					${hat.profile.stat(__("Ordered"), format_currency(w.ordered, "ALL", 0))}
					${hat.profile.stat(
						__("Last request"),
						w.last_order ? frappe.datetime.str_to_user(w.last_order) : "–"
					)}
					${hat.profile.stat(
						__("Your review"),
						w.review ? hat.profile.stars(w.review.rating) : __("Not yet")
					)}
				</div>
				${to_rate}
			</div>`;
	}

	products_html() {
		const esc = frappe.utils.escape_html;
		const { listings, total } = this.data.products;
		if (!listings.length) return "";
		const cards = listings
			.map((l) => {
				const image = l.image
					? `<img src="${encodeURI(l.image)}" alt="" loading="lazy">`
					: `<span>${esc(frappe.get_abbr(l.title || l.item))}</span>`;
				const price =
					l.price_type === "Price on Request" || !l.price
						? `<span class="text-muted small">${__("Price on request")}</span>`
						: `<b>${format_currency(
								l.price,
								"ALL",
								0
						  )}</b> <span class="text-muted small">/ ${esc(__(l.uom || ""))}</span>`;
				return `
					<a class="hat-profile-card hat-profile-product" href="/desk/hat-product/${encodeURIComponent(
						l.item
					)}">
						<div class="hat-profile-product-photo">${image}</div>
						<div class="hat-profile-product-name">${esc(l.title || l.item)}</div>
						<div class="text-muted small">${esc(l.item_group || "")}</div>
						<div>${price}</div>
						${
							l.availability === "Out of Stock"
								? `<span class="indicator-pill red">${__("Out of stock")}</span>`
								: ""
						}
					</a>`;
			})
			.join("");
		const more =
			total > listings.length
				? `<a href="#" data-products class="small">${__("All {0} products", [total])}</a>`
				: "";
		return `
			<div class="hat-profile-section">
				<h4>${__("Products")} <span class="text-muted">(${total})</span></h4>
				<div class="hat-profile-products">${cards}</div>
				${more}
			</div>`;
	}

	reviews_html() {
		const esc = frappe.utils.escape_html;
		const reviews = this.data.reviews;
		const body = reviews.length
			? reviews
					.map(
						(r) => `
					<div class="hat-profile-review">
						<div class="hat-profile-review-head">
							${hat.profile.stars(r.rating)}
							<b>${esc(r.hotel_name)}</b>
							<span class="indicator-pill ${r.review_type === "Overall" ? "blue" : "gray"}">${
							r.review_type === "Overall" ? __("Overall review") : __("Order rating")
						}</span>
							<span class="text-muted small">${frappe.datetime.comment_when(r.modified)}</span>
						</div>
						${r.comment ? `<div class="hat-profile-text">${esc(r.comment)}</div>` : ""}
					</div>`
					)
					.join("")
			: `<div class="text-muted hat-profile-empty">${__("No reviews yet.")}</div>`;
		return `
			<div class="hat-profile-section">
				<h4>${__("Reviews from clients")}</h4>
				<div class="hat-profile-card">${body}</div>
			</div>`;
	}
};

// Customer (Hotel) and Supplier (Distributor) forms: a read-only profile tab, filled when the form
// loads. The tab and its HTML field are custom fields (see install.get_custom_fields).
hat.profile.render_tab = (frm, View) => {
	const field = frm.get_field("hat_profile_html");
	if (!field || frm.is_new()) return;
	const $body = $(`<div class="hat-profile hat-profile-in-form"></div>`);
	field.$wrapper.empty().append($body);
	new View($body).load(frm.doc.name);
};

// Clients (docs/specs/clients.md): a client's type belongs to its sector, and the sector says
// which details it has (stars and rooms, seats). Used in depends_on of Customer and HAT Join Request.
frappe.provide("hat.clients");

hat.clients.has = (doc, flag, field = "hat_client_sector") =>
	!!frappe.boot.hat_client_sectors?.[doc[field]]?.[flag];

// Clients are customers in the sector groups under Commercial (hat/clients.py)
hat.clients.groups = () => Object.keys(frappe.boot.hat_client_groups || {});
hat.clients.filters = () => ({ customer_group: ["in", hat.clients.groups()] });
hat.clients.is_client_doc = (doc) =>
	!!(frappe.boot.hat_client_groups?.[doc.customer_group] || doc.hat_client_sector);

// Type limited to the sector; choosing a type first fills the sector; changing the sector clears a
// type of another sector.
hat.clients.setup_form = (doctype, sector_field, type_field) => {
	frappe.ui.form.on(doctype, {
		setup(frm) {
			frm.set_query(type_field, () => ({
				filters: Object.assign(
					{ disabled: 0 },
					frm.doc[sector_field] ? { sector: frm.doc[sector_field] } : {}
				),
			}));
		},
		[sector_field](frm) {
			const type = frm.doc[type_field];
			if (!type) return;
			frappe.db.get_value("HAT Client Type", type, "sector").then(({ message }) => {
				if (message?.sector !== frm.doc[sector_field]) frm.set_value(type_field, "");
			});
		},
		[type_field](frm) {
			const type = frm.doc[type_field];
			if (!type || frm.doc[sector_field]) return;
			frappe.db
				.get_value("HAT Client Type", type, "sector")
				.then(
					({ message }) => message?.sector && frm.set_value(sector_field, message.sector)
				);
		},
	});
};

hat.clients.setup_form("Customer", "hat_client_sector", "hat_hotel_type");
hat.clients.setup_form("HAT Join Request", "client_sector", "hotel_type");

// A client's customer group and sector go together: choosing one sets the other.
frappe.ui.form.on("Customer", {
	refresh(frm) {
		const client = hat.clients.is_client_doc(frm.doc);
		frm.toggle_reqd("hat_client_sector", client);
		if (client && !frm.is_new()) hat.profile.render_tab(frm, hat.profile.HotelView);
	},
	customer_group(frm) {
		const sector = frappe.boot.hat_client_groups?.[frm.doc.customer_group];
		if (sector && frm.doc.hat_client_sector !== sector)
			frm.set_value("hat_client_sector", sector);
		frm.toggle_reqd("hat_client_sector", hat.clients.is_client_doc(frm.doc));
	},
	hat_client_sector(frm) {
		const group = frappe.boot.hat_client_sectors?.[frm.doc.hat_client_sector]?.customer_group;
		if (group && frm.doc.customer_group !== group) frm.set_value("customer_group", group);
	},
});

frappe.ui.form.on("Supplier", {
	refresh(frm) {
		if (frm.doc.supplier_group === "Distributor")
			hat.profile.render_tab(frm, hat.profile.DistributorView);
	},
});

frappe.dom.set_style(`
	.hat-profile { padding: var(--padding-md) 0 var(--padding-xl); display: flex; flex-direction: column; gap: var(--margin-lg); }
	.hat-profile-in-form { padding-top: 0; }
	.hat-profile-loading, .hat-profile-empty { padding: var(--padding-lg); }
	.hat-profile-card { background: var(--card-bg); border: 1px solid var(--border-color); border-radius: var(--border-radius-lg); overflow: hidden; }
	.hat-profile-section h4 { margin-bottom: var(--margin-sm); }
	.hat-profile-stars { color: var(--yellow-600, #d97706); }

	.hat-profile-head { display: grid; grid-template-columns: 160px minmax(0, 1fr) minmax(240px, 320px); }
	.hat-profile-logo { background: #fff; display: flex; align-items: center; justify-content: center; padding: var(--padding-md); border-right: 1px solid var(--border-color); color: var(--text-muted); font-size: 2rem; font-weight: 600; min-height: 160px; }
	.hat-profile-logo img { max-width: 100%; max-height: 140px; object-fit: contain; }
	.hat-profile-info { padding: var(--padding-lg); display: flex; flex-direction: column; gap: var(--padding-xs); min-width: 0; }
	.hat-profile-title { margin: 0; font-size: var(--text-2xl); }
	.hat-profile-pills, .hat-profile-tags { display: flex; flex-wrap: wrap; gap: var(--padding-xs); }
	.hat-profile-tag { font-size: var(--text-sm); padding: 2px 8px; border-radius: var(--border-radius-full, 999px); background: var(--subtle-fg, var(--gray-100)); }
	.hat-profile-text { color: var(--text-color); line-height: 1.6; max-width: 70ch; }
	.hat-profile-address { white-space: pre-line; }
	.hat-profile-actions { display: flex; flex-wrap: wrap; gap: var(--padding-sm); margin-top: var(--margin-sm); }
	.hat-profile-side { padding: var(--padding-lg); border-left: 1px solid var(--border-color); display: flex; flex-direction: column; gap: var(--padding-xs); }
	.hat-profile-fact { display: flex; justify-content: space-between; gap: var(--padding-md); font-size: var(--text-sm); }
	.hat-profile-fact span:last-child { text-align: right; }
	.hat-profile-contact { display: flex; flex-direction: column; gap: 2px; font-size: var(--text-sm); padding-top: var(--padding-xs); margin-top: var(--padding-xs); border-top: 1px solid var(--border-color); word-break: break-word; }

	.hat-profile-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); }
	.hat-profile-stat { padding: var(--padding-md); border-right: 1px solid var(--border-color); }
	.hat-profile-stat:last-child { border-right: 0; }
	.hat-profile-stat-value { font-size: var(--text-lg); font-weight: 600; color: var(--heading-color); }
	.hat-profile-rate { display: flex; flex-wrap: wrap; align-items: center; gap: var(--padding-xs); margin-top: var(--margin-sm); }

	.hat-profile-products { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: var(--margin-md); margin-bottom: var(--margin-sm); }
	.hat-profile-product { padding: var(--padding-sm); display: flex; flex-direction: column; gap: 2px; color: inherit; text-decoration: none; }
	.hat-profile-product:hover { border-color: var(--gray-400); text-decoration: none; }
	.hat-profile-product-photo { height: 110px; background: #fff; display: flex; align-items: center; justify-content: center; margin-bottom: var(--margin-xs); color: var(--text-muted); font-weight: 600; }
	.hat-profile-product-photo img { max-width: 100%; max-height: 100%; object-fit: contain; }
	.hat-profile-product-name { font-weight: 600; color: var(--heading-color); line-height: 1.3; }

	.hat-profile-review { padding: var(--padding-md); border-bottom: 1px solid var(--border-color); display: flex; flex-direction: column; gap: var(--padding-xs); }
	.hat-profile-review:last-child { border-bottom: 0; }
	.hat-profile-review-head { display: flex; flex-wrap: wrap; align-items: center; gap: var(--padding-sm); }

	.hat-profile-table-wrap { overflow-x: auto; margin-top: var(--margin-sm); }
	.hat-profile-table { margin: 0; min-width: 560px; }
	.hat-profile-table th { font-weight: 500; color: var(--text-muted); font-size: var(--text-sm); white-space: nowrap; }
	.hat-profile-table td, .hat-profile-table th { padding: var(--padding-sm) var(--padding-md); vertical-align: middle; }

	@media (max-width: 900px) {
		.hat-profile-head { grid-template-columns: 1fr; }
		.hat-profile-logo { border-right: 0; border-bottom: 1px solid var(--border-color); min-height: 120px; }
		.hat-profile-side { border-left: 0; border-top: 1px solid var(--border-color); }
	}
`);
