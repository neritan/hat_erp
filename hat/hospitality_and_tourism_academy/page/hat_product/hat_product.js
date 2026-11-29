// The hotel's two read-only pages (docs/specs/hotel-navigation.md):
// - /desk/hat-product/<listing>: the listing profile, the other listings of the same product side
//   by side, and more listings of the same category;
// - /desk/hat-product/<item>: the product profile, i.e. the product (item) with all its offers,
//   narrowed by variant chips (Brand, Type, Weight...).

frappe.pages["hat-product"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Product"),
		single_column: true,
	});
	wrapper.product_page = new HATProductPage(page);
};

frappe.pages["hat-product"].on_page_show = (wrapper) => {
	wrapper.product_page.load(frappe.get_route()[1]);
};

const PRODUCT_API = "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing";
const listing_url = (name) => `/desk/hat-product/${encodeURIComponent(name)}`;

class HATProductPage {
	constructor(page) {
		this.page = page;
		this.offers = {};
		this.$body = $(`<div class="hat-product"></div>`).appendTo(page.main);
		this.page.set_secondary_action(
			__("Marketplace"),
			() => frappe.set_route("hat-marketplace"),
			"store"
		);

		if (frappe.user.has_role("HAT Staff") || frappe.user.has_role("System Manager")) {
			this.hotel_field = this.page.add_field({
				fieldname: "hotel",
				fieldtype: "Link",
				options: "Customer",
				label: __("Prices for hotel"),
				get_query: () => ({ filters: { customer_group: "Hotel" } }),
				change: () => this.load(this.route),
			});
		}

		this.$body.on("click", "[data-lp-add], [data-add-listing]", (e) => {
			const $button = $(e.currentTarget);
			const offer =
				this.offers[$button.attr("data-lp-add") || $button.attr("data-add-listing")];
			hat.marketplace.add_to_order(offer, this.hotel || undefined);
		});
		this.$body.on("click", "[data-request-quotes]", () => {
			hat.marketplace.request_quotes(this.data.product, this.hotel || undefined);
		});
		// Variant chips narrow the product's offers; choosing a chip again clears it
		this.$body.on("click", "[data-chip-attribute]", (e) => {
			const $chip = $(e.currentTarget);
			const attribute = $chip.attr("data-chip-attribute");
			const value = $chip.attr("data-chip-value");
			if (this.selected[attribute] === value) delete this.selected[attribute];
			else this.selected[attribute] = value;
			this.$body.find(".hat-pp-chips").replaceWith(this.chips_html());
			this.$body.find("#offers").replaceWith(this.product_offers_html());
		});
	}

	async load(route) {
		if (!route) {
			frappe.set_route("hat-marketplace");
			return;
		}
		this.route = route;
		this.$body.html(`<div class="text-muted hat-pp-loading">${__("Loading…")}</div>`);
		let message;
		try {
			({ message } = await frappe.call({
				method: `${PRODUCT_API}.get_product`,
				args: { item: route, hotel: this.hotel_field?.get_value() || null },
			}));
		} catch {
			this.$body.html(
				`<div class="text-muted hat-pp-loading">${__(
					"This product is not on the marketplace."
				)} <a href="/desk/hat-marketplace">${__("Back to the Marketplace")}</a></div>`
			);
			return;
		}
		this.data = message;
		this.hotel = message.hotel;
		this.offers = {};
		this.selected = {};
		message.offers.forEach((offer) => (this.offers[offer.name] = offer));
		const listing = message.listing;
		if (!listing) {
			// The product profile: the product with all its offers
			this.page.set_title(message.product.item_name);
			this.$body.html(
				[this.product_html(), this.product_offers_html(), this.related_html()].join("")
			);
			return;
		}
		this.page.set_title(listing.title);
		const distributor = message.distributors.find((d) => d.name === listing.distributor);
		this.$body.html(
			[
				hat.marketplace.listing_profile_html(listing, distributor, {
					hotel: this.hotel,
					can_add: true,
				}),
				this.offers_html(),
				this.related_html(),
			].join("")
		);
		if (location.hash === "#offers") {
			this.$body.find("#offers")[0]?.scrollIntoView({ behavior: "smooth" });
		}
		// Insights: a hotel opening a listing counts as a view of it
		if (hat.profile.is_only("Hotel") && this.counted !== listing.name) {
			this.counted = listing.name;
			frappe.call({
				method: `${PRODUCT_API}.record_listing_view`,
				args: { listing: listing.name },
				type: "POST",
			});
		}
	}

	// Brand and attribute values of an offer, as [attribute, value] pairs
	variant_of(offer) {
		return [
			...(offer.brand ? [["Brand", offer.brand]] : []),
			...(offer.attributes || []).map((a) => [a.attribute, a.value]),
		];
	}

	// The product profile's head: picture, name, category, offers, lowest price, description
	product_html() {
		const esc = frappe.utils.escape_html;
		const { product, offers, unavailable } = this.data;
		const picture = product.image || offers.find((o) => o.image)?.image;
		const image = picture
			? `<img src="${encodeURI(picture)}" alt="${esc(product.item_name)}">`
			: `<span>${esc(frappe.get_abbr(product.item_name || ""))}</span>`;
		const rates = offers
			.filter((o) => o.availability === "Available")
			.flatMap((o) => (o.tiers?.length ? o.tiers.map((t) => t.rate) : [o.rate]))
			.filter((r) => r !== null && r !== undefined);
		const lowest = rates.length
			? `<div class="hat-pp-price"><span class="hat-pp-from">${__(
					"from"
			  )}</span> ${format_currency(Math.min(...rates), "ALL", 0)}</div>`
			: `<div class="hat-pp-price text-muted">${__("Price on request")}</div>`;
		const distributors = new Set(offers.map((o) => o.distributor)).size;
		const quote = frappe.model.can_create("HAT Quote Request")
			? `<div class="hat-pp-actions"><button class="btn btn-default" data-request-quotes
				title="${__("Ask all distributors of this category for a price")}">${__(
					"Request quote"
			  )}</button></div>`
			: "";
		const note = unavailable
			? `<div class="alert alert-warning small">${__(
					"This offer is no longer on the marketplace. Here are the other offers for {0}.",
					[esc(product.item_name)]
			  )}</div>`
			: "";
		return `
			${note}
			<div class="hat-pp-card hat-pp-summary">
				<div class="hat-pp-photo"><div class="hat-pp-photo-main">${image}</div></div>
				<div class="hat-pp-info">
					${hat.marketplace.breadcrumb_html(product.item_group)}
					<h2 class="hat-pp-title">${esc(product.item_name)}</h2>
					<div class="text-muted small">${[
						offers.length === 1 ? __("1 offer") : __("{0} offers", [offers.length]),
						distributors === 1
							? __("1 distributor")
							: __("{0} distributors", [distributors]),
						this.hotel
							? __("Prices for {0}.", [esc(this.hotel)])
							: __("Public prices."),
					].join(" · ")}</div>
					${lowest}
					${this.chips_html()}
					${quote}
					${
						product.description
							? `<div class="hat-pp-description"><div class="hat-pp-label">${__(
									"Description"
							  )}</div><div class="hat-pp-text">${product.description}</div></div>`
							: ""
					}
				</div>
			</div>`;
	}

	// One row of chips per attribute whose values differ between the offers
	chips_html() {
		const esc = frappe.utils.escape_html;
		const values = {};
		this.data.offers.forEach((offer) =>
			this.variant_of(offer).forEach(([attribute, value]) => {
				(values[attribute] ||= new Set()).add(value);
			})
		);
		const rows = Object.entries(values)
			.filter(([, set]) => set.size > 1)
			.map(
				([attribute, set]) => `
				<div class="hat-pp-chip-row">
					<span class="text-muted small">${esc(__(attribute))}</span>
					${[...set]
						.sort((a, b) => a.localeCompare(b, undefined, { numeric: true }))
						.map(
							(value) =>
								`<button type="button" class="hat-pp-chip${
									this.selected[attribute] === value ? " active" : ""
								}" data-chip-attribute="${esc(attribute)}" data-chip-value="${esc(
									value
								)}">${esc(value)}</button>`
						)
						.join("")}
				</div>`
			)
			.join("");
		return `<div class="hat-pp-chips">${rows}</div>`;
	}

	// All the product's offers, narrowed by the chosen chips
	product_offers_html() {
		const esc = frappe.utils.escape_html;
		const offers = this.data.offers.filter((offer) => {
			const variant = Object.fromEntries(this.variant_of(offer));
			return Object.entries(this.selected).every(([a, v]) => variant[a] === v);
		});
		const title =
			offers.length === this.data.offers.length
				? __("All offers for {0}", [esc(this.data.product.item_name)])
				: __("{0} of {1} offers", [offers.length, this.data.offers.length]);
		return `
			<div class="hat-pp-section" id="offers">
				<div class="hat-pp-section-head"><h4>${title}</h4></div>
				${
					offers.length
						? this.offers_table(offers)
						: `<div class="text-muted small">${__(
								"No offer has all the chosen values."
						  )}</div>`
				}
			</div>`;
	}

	price_cell(offer) {
		if (offer.rate === null) return `<span class="text-muted">${__("On request")}</span>`;
		const esc = frappe.utils.escape_html;
		const unit = `<span class="text-muted small"> / ${esc(__(offer.uom))}</span>`;
		if (offer.tiers && offer.tiers.length) {
			const rows = offer.tiers
				.map(
					(t, i) =>
						`<div>${hat.marketplace.tier_label(offer.tiers, i)}: <b>${format_currency(
							t.rate,
							"ALL",
							0
						)}</b>${
							t.rate < t.price
								? ` <s class="text-muted">${format_currency(
										t.price,
										"ALL",
										0
								  )}</s>`
								: ""
						}</div>`
				)
				.join("");
			return `<div class="small">${rows}</div><div class="text-muted small">${__("per {0}", [
				esc(__(offer.uom)),
			])}</div>`;
		}
		const was =
			offer.rate < offer.price
				? `<div class="text-muted small"><s>${format_currency(
						offer.price,
						"ALL",
						0
				  )}</s> ${__("public price")}</div>`
				: "";
		return `<b>${format_currency(offer.rate, "ALL", 0)}</b>${unit}${was}`;
	}

	// The other listings of the same item, side by side
	offers_html() {
		const esc = frappe.utils.escape_html;
		const { listing, product } = this.data;
		const others = this.data.offers.filter((o) => o.name !== listing.name);
		const quote = frappe.model.can_create("HAT Quote Request")
			? `<button class="btn btn-default btn-xs" data-request-quotes
				title="${__("Ask all distributors of this category for a price")}">${__("Request quote")}</button>`
			: "";
		if (!others.length) {
			return quote
				? `<div class="hat-pp-section" id="offers"><div class="text-muted small">${__(
						"No other offers for {0}.",
						[esc(product.item_name)]
				  )} ${quote}</div></div>`
				: "";
		}
		return `
			<div class="hat-pp-section" id="offers">
				<div class="hat-pp-section-head">
					<h4>${__("Other offers for {0}", [
						`<a href="${hat.marketplace.product_url(product.name)}">${esc(
							product.item_name
						)}</a>`,
					])}</h4>
					${quote}
				</div>
				${this.offers_table(others)}
			</div>`;
	}

	// Offers side by side; each listing name opens its listing profile
	offers_table(offers) {
		const esc = frappe.utils.escape_html;
		const rows = offers
			.map((offer) => {
				const rating = offer.distributor_rating
					? `<span class="hat-pp-rating">★ ${(offer.distributor_rating * 5).toFixed(
							1
					  )}</span>`
					: `<span class="text-muted small">${__("No ratings yet")}</span>`;
				let action = "";
				if (offer.availability !== "Available") {
					action = `<span class="indicator-pill red">${__("Out of stock")}</span>`;
				} else if (hat.marketplace.can_order()) {
					action = `<button class="btn btn-xs btn-primary" data-add-listing="${esc(
						offer.name
					)}">${__("Add to cart")}</button>`;
				}
				const pills = [
					offer.best_price
						? `<span class="indicator-pill green">${__("Best price")}</span>`
						: "",
					hat.marketplace.discount_html(offer.discount),
				]
					.filter(Boolean)
					.join(" ");
				const variant = this.variant_of(offer)
					.map(([a, v]) => `${esc(__(a))}: ${esc(v)}`)
					.join(" · ");
				const thumb = offer.image
					? `<img src="${encodeURI(offer.image)}" alt="" loading="lazy">`
					: `<span>${esc(frappe.get_abbr(offer.title || ""))}</span>`;
				return `
					<tr>
						<td class="hat-pp-offer-thumb"><a href="${listing_url(offer.name)}" tabindex="-1">${thumb}</a></td>
						<td>
							<a class="hat-pp-offer-title" href="${listing_url(offer.name)}">${esc(offer.title)}</a>
							${variant ? `<div class="text-muted small">${variant}</div>` : ""}
							${pills ? `<div>${pills}</div>` : ""}
							<div class="text-muted small"><a href="/desk/hat-distributor/${encodeURIComponent(
								offer.distributor
							)}">${esc(offer.distributor_name)}</a></div>
						</td>
						<td>${rating}</td>
						<td>${this.price_cell(offer)}</td>
						<td>${esc(String(offer.minimum_qty))} ${esc(__(offer.uom))}</td>
						<td>${offer.lead_time_days ? __("{0} days", [offer.lead_time_days]) : "–"}</td>
						<td class="text-right">${action}</td>
					</tr>`;
			})
			.join("");
		return `
			<div class="hat-pp-card hat-pp-table-wrap">
				<table class="table hat-pp-table">
					<thead><tr>
						<th></th>
						<th>${__("Listing")}</th>
						<th>${__("Rating")}</th>
						<th>${__("Price")}</th>
						<th>${__("Minimum order")}</th>
						<th>${__("Lead time")}</th>
						<th></th>
					</tr></thead>
					<tbody>${rows}</tbody>
				</table>
			</div>`;
	}

	related_html() {
		const esc = frappe.utils.escape_html;
		const { related } = this.data;
		const item_group = (this.data.listing || this.data.product).item_group;
		if (!related.length) return "";
		const cards = related
			.map((item) => {
				const image = item.image
					? `<img src="${encodeURI(item.image)}" alt="" loading="lazy">`
					: `<span>${esc(frappe.get_abbr(item.title || ""))}</span>`;
				const price =
					item.lowest_rate === null
						? `<span class="text-muted small">${__("Price on request")}</span>`
						: `<b>${format_currency(item.lowest_rate, "ALL", 0)}</b>`;
				return `
					<a class="hat-pp-card hat-pp-related-card" href="${listing_url(item.name)}">
						<div class="hat-pp-related-photo">${image}</div>
						<div class="hat-pp-related-name">${esc(item.title)}</div>
						<div>${price}</div>
						<div class="text-muted small">${esc(item.distributor_name || "")}</div>
					</a>`;
			})
			.join("");
		return `
			<div class="hat-pp-section">
				<h4>${__("More in {0}", [esc(__(item_group))])}</h4>
				<div class="hat-pp-related">${cards}</div>
			</div>`;
	}
}

frappe.dom.set_style(`
	.hat-product { padding: var(--padding-md) 0 var(--padding-xl); display: flex; flex-direction: column; gap: var(--margin-lg); }
	.hat-pp-loading { padding: var(--padding-lg); }
	.hat-pp-section-head { display: flex; align-items: center; justify-content: space-between; gap: var(--padding-sm); margin-bottom: var(--margin-sm); }
	.hat-pp-section-head h4 { margin: 0; }
	.hat-pp-offer-title { font-weight: 600; color: var(--heading-color); }
	.hat-pp-table-wrap { overflow-x: auto; }
	.hat-pp-table { margin: 0; min-width: 640px; }
	.hat-pp-table th { font-weight: 500; color: var(--text-muted); font-size: var(--text-sm); white-space: nowrap; }
	.hat-pp-table td, .hat-pp-table th { padding: var(--padding-sm) var(--padding-md); vertical-align: middle; }
	.hat-pp-offer-thumb { width: 64px; }
	.hat-pp-offer-thumb a { width: 48px; height: 48px; display: flex; align-items: center; justify-content: center; background: #fff; border-radius: var(--border-radius); color: var(--text-muted); font-weight: 600; }
	.hat-pp-offer-thumb img { max-width: 100%; max-height: 100%; object-fit: contain; }
	.hat-pp-chips { display: flex; flex-direction: column; gap: var(--padding-xs); margin: var(--margin-sm) 0; }
	.hat-pp-chip-row { display: flex; flex-wrap: wrap; align-items: center; gap: var(--padding-xs); }
	.hat-pp-chip-row > span { min-width: 80px; }
	.hat-pp-chip { border: 1px solid var(--border-color); background: var(--card-bg); border-radius: 999px; padding: 2px 10px; font-size: var(--text-sm); color: var(--text-color); }
	.hat-pp-chip:hover { border-color: var(--gray-500); }
	.hat-pp-chip.active { background: var(--primary); border-color: var(--primary); color: var(--white, #fff); }

	.hat-pp-related { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: var(--margin-md); }
	.hat-pp-related-card { padding: var(--padding-sm); display: flex; flex-direction: column; gap: 2px; color: inherit; text-decoration: none; }
	.hat-pp-related-card:hover { border-color: var(--gray-400); text-decoration: none; }
	.hat-pp-related-photo { height: 110px; background: #fff; display: flex; align-items: center; justify-content: center; margin-bottom: var(--margin-xs); color: var(--text-muted); font-weight: 600; }
	.hat-pp-related-photo img { max-width: 100%; max-height: 100%; object-fit: contain; }
	.hat-pp-related-name { font-weight: 600; color: var(--heading-color); line-height: 1.3; }
`);
