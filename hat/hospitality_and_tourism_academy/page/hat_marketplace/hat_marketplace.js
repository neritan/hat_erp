// Listings on the HAT marketplace: one card per distributor's listing, most complete first
// (docs/specs/listing-facts-insights.md). A card opens the listing profile; its product name and
// "N other offers" open the product profile (docs/specs/hotel-navigation.md).

frappe.pages["hat-marketplace"].on_page_load = (wrapper) => {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("Marketplace"),
		single_column: true,
	});
	wrapper.marketplace = new HATMarketplace(page);
};

frappe.pages["hat-marketplace"].on_page_show = (wrapper) => {
	// e.g. "All products from this distributor", or a category in a profile's breadcrumb
	const { distributor, item_group } = frappe.route_options || {};
	if (distributor || item_group) {
		frappe.route_options = null;
		const field = distributor ? "distributor" : "item_group";
		wrapper.marketplace[field].set_value(distributor || item_group);
		wrapper.marketplace.update_cart_count();
		return; // setting the filter refreshes the list
	}
	wrapper.marketplace.refresh();
	wrapper.marketplace.update_cart_count();
};

const MARKETPLACE_API = "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing";
const is_staff = () => frappe.user.has_role("HAT Staff") || frappe.user.has_role("System Manager");

// How products are laid out; the choice is remembered per browser. Icons exist on Frappe 16 and 17.
const VIEWS = ["grid", "supplier", "compact"];
const VIEW_OPTIONS = {
	grid: { label: () => __("Grid"), icon: "layout-grid" },
	supplier: { label: () => __("Supplier cards"), icon: "store" },
	compact: { label: () => __("Compact list"), icon: "list" },
};
const VIEW_KEY = "hat-marketplace-view";
const listing_url = (name) => `/desk/hat-product/${encodeURIComponent(name)}`;
const saved_view = () => {
	try {
		const view = localStorage.getItem(VIEW_KEY);
		return VIEWS.includes(view) ? view : "grid";
	} catch {
		return "grid";
	}
};

class HATMarketplace {
	constructor(page) {
		this.page = page;
		this.page_length = 24;
		this.listings = {};
		this.listing_list = [];
		this.make_filters();
		this.$body = $(`
			<div class="hat-marketplace">
				<div class="hat-mp-summary text-muted small"></div>
				<div class="hat-mp-grid"></div>
				<div class="hat-mp-more"></div>
			</div>`).appendTo(page.main);
		this.$grid = this.$body.find(".hat-mp-grid");
		this.$more = this.$body.find(".hat-mp-more");
		this.$summary = this.$body.find(".hat-mp-summary");
		this.$grid.on("click", "[data-add-listing]", (e) => {
			const listing = this.listings[$(e.currentTarget).attr("data-add-listing")];
			// the compact list has its own quantity box next to the button
			const qty = flt($(e.currentTarget).closest(".hat-mp-row").find(".hat-mp-qty").val());
			hat.marketplace.add_to_order(listing, this.hotel || undefined, qty || undefined);
		});
		this.$grid.on("click", "[data-step]", (e) => {
			const $qty = $(e.currentTarget).siblings(".hat-mp-qty");
			const min = flt($qty.attr("min")) || 1;
			$qty.val(Math.max(min, flt($qty.val()) + flt($(e.currentTarget).attr("data-step"))));
		});
		// clicking a distributor's name filters the marketplace to that distributor
		this.$grid.on("click", "[data-filter-distributor]", (e) => {
			e.preventDefault();
			this.distributor.set_value($(e.currentTarget).attr("data-filter-distributor"));
			window.scrollTo({ top: 0, behavior: "smooth" });
		});
		this.$grid.on("click", "[data-request-quotes]", (e) => {
			const listing = this.listings[$(e.currentTarget).attr("data-request-quotes")];
			hat.marketplace.request_quotes(
				{ name: listing.item, item_name: listing.item_name },
				this.hotel || undefined
			);
		});
		this.$more.on("click", "button", () => this.refresh(true));
		// The title bar as on a Frappe list: the view switcher, then a reload icon
		this.view_name = saved_view();
		this.make_view_switcher();
		this.page.add_action_icon("refresh-cw", () => this.refresh(), "", __("Reload"));
		// Frappe hides the switcher and the icon on medium and small screens; the menu always shows
		VIEWS.forEach((view) =>
			this.page.add_menu_item(VIEW_OPTIONS[view].label(), () => this.set_view(view), true)
		);
		this.page.add_menu_item(__("Reload"), () => this.refresh(), true);
		if (frappe.model.can_create("HAT Order Request")) {
			// namespaced and unbound first, so a re-created page never stacks handlers
			$(document)
				.off("hat:cart-count.hat-marketplace")
				.on("hat:cart-count.hat-marketplace", () => this.update_cart_count());
		}
	}

	async update_cart_count() {
		if (!frappe.model.can_create("HAT Order Request")) return;
		const { message: count } = await frappe.call("hat.cart.get_cart_count", {
			hotel: this.hotel_field?.get_value() || null,
		});
		this.page.set_primary_action(
			count ? __("Cart ({0})", [count]) : __("Cart"),
			() => frappe.set_route("hat-cart"),
			"shopping-cart"
		);
	}

	// A dropdown button showing the current view, like the "List View" switcher of a Frappe list.
	// Drawn again on a change so its icon follows the view.
	make_view_switcher() {
		this.$view_switcher?.remove();
		const current = VIEW_OPTIONS[this.view_name];
		const $menu = this.page.add_custom_button_group(current.label(), current.icon);
		this.$view_switcher = $menu.closest(".custom-btn-group").addClass("hat-mp-view-switcher");
		VIEWS.filter((view) => view !== this.view_name).forEach((view) => {
			this.page.add_custom_menu_item(
				$menu,
				VIEW_OPTIONS[view].label(),
				() => this.set_view(view),
				true,
				null,
				VIEW_OPTIONS[view].icon
			);
		});
	}

	set_view(view) {
		this.view_name = view;
		try {
			localStorage.setItem(VIEW_KEY, view);
		} catch {
			// private window or blocked storage: the choice just isn't remembered
		}
		this.make_view_switcher();
		this.render();
	}

	make_filters() {
		const refresh = frappe.utils.debounce(() => this.refresh(), 300);
		this.search = this.page.add_field({
			fieldname: "search",
			fieldtype: "Data",
			label: __("Search product"),
			change: refresh,
		});
		this.search.$input.on("input", refresh);
		this.item_group = this.page.add_field({
			fieldname: "item_group",
			fieldtype: "Link",
			options: "Item Group",
			label: __("Category"),
			change: refresh,
		});
		this.distributor = this.page.add_field({
			fieldname: "distributor",
			fieldtype: "Link",
			options: "Supplier",
			label: __("Distributor"),
			// Server-side: hotels may not filter on hat_verified themselves
			get_query: () => ({
				query: "hat.hospitality_and_tourism_academy.doctype.hat_listing.hat_listing.verified_distributor_query",
			}),
			change: refresh,
		});
		this.dietary_tag = this.page.add_field({
			fieldname: "dietary_tag",
			fieldtype: "Link",
			options: "HAT Dietary Tag",
			label: __("Dietary"),
			get_query: () => ({ filters: { disabled: 0 } }),
			change: refresh,
		});
		this.free_from = this.page.add_field({
			fieldname: "free_from",
			fieldtype: "Link",
			options: "HAT Allergen",
			label: __("Free from"),
			change: refresh,
		});
		if (is_staff()) {
			this.hotel_field = this.page.add_field({
				fieldname: "hotel",
				fieldtype: "Link",
				options: "Customer",
				label: __("Prices for hotel"),
				get_query: () => ({ filters: { customer_group: "Hotel" } }),
				change: () => {
					refresh();
					this.update_cart_count();
				},
			});
		}
		this.available_only = this.page.add_field({
			fieldname: "available_only",
			fieldtype: "Check",
			label: __("Available only"),
			change: refresh,
		});
		if (frappe.user.has_role("Hotel") || is_staff()) {
			this.in_my_region = this.page.add_field({
				fieldname: "in_my_region",
				fieldtype: "Check",
				label: __("Delivers to my region"),
				change: refresh,
			});
		}
		this.make_filter_area(refresh);
	}

	// Right of the fields, as on the HAT Listing list: Frappe's Filter button (any condition on a
	// listing's fields, with a × that clears every filter) and Frappe's sort selector.
	make_filter_area(refresh) {
		this.$filter_section = $(`<div class="filter-section flex hat-mp-filter-section">
			<div class="filter-selector">
				<div class="btn-group">
					<button class="btn btn-default btn-sm filter-button">
						<span class="filter-icon button-icon">${frappe.utils.icon("funnel")}</span>
						<span class="button-label hidden-xs">${__("Filter")}</span>
					</button>
					<button class="btn btn-default btn-sm filter-x-button" title="${__("Clear all filters")}">
						<span class="filter-icon button-icon">${frappe.utils.icon("x")}</span>
					</button>
				</div>
			</div>
		</div>`).appendTo(this.page.page_form);
		// The fields in a wrapping block beside the buttons, as on a Frappe list
		$('<div class="standard-filter-section flex hat-mp-fields"></div>')
			.append(this.page.page_form.children(".frappe-control"))
			.prependTo(this.page.page_form);
		const $selector = this.$filter_section.find(".filter-selector");
		// The filter needs the listing's fields, which a list view loads first
		frappe.model.with_doctype("HAT Listing", () => {
			this.filter_group = new frappe.ui.FilterGroup({
				parent: $selector,
				doctype: "HAT Listing",
				filter_button: $selector.find(".filter-button"),
				filter_x_button: $selector.find(".filter-x-button"),
				default_filters: [],
				on_change: refresh,
			});
			// The list's × also clears the fields beside the button. Bound after the FilterGroup's
			// own handler, so the listing conditions are already gone when the page reloads.
			$selector.find(".filter-x-button").on("click", () => this.clear_fields());
		});

		this.sort_by = "completeness";
		this.sort_order = "desc";
		this.sort_selector = new frappe.ui.SortSelector({
			parent: this.$filter_section,
			args: {
				sort_by: this.sort_by,
				sort_by_label: __("Most complete"),
				sort_order: this.sort_order,
				options: [
					{ fieldname: "completeness", label: __("Most complete") },
					{ fieldname: "creation", label: __("Created On") },
					{ fieldname: "title", label: __("Name") },
				],
			},
			onchange: (sort_by, sort_order) => {
				this.sort_by = sort_by;
				this.sort_order = sort_order;
				this.refresh();
			},
		});
	}

	async clear_fields() {
		const fields = [
			this.search,
			this.item_group,
			this.distributor,
			this.dietary_tag,
			this.free_from,
			this.available_only,
			this.in_my_region,
		].filter(Boolean);
		for (const field of fields)
			if (field.get_value()) await field.set_value(field.df.fieldtype === "Check" ? 0 : "");
		this.refresh();
	}

	async refresh(append = false) {
		const start = append ? this.loaded : 0;
		const { message } = await frappe.call({
			method: `${MARKETPLACE_API}.get_marketplace`,
			args: {
				search: this.search.get_value() || null,
				item_group: this.item_group.get_value() || null,
				distributor: this.distributor.get_value() || null,
				dietary_tag: this.dietary_tag.get_value() || null,
				free_from: this.free_from.get_value() || null,
				hotel: this.hotel_field?.get_value() || null,
				available_only: this.available_only.get_value() ? 1 : 0,
				in_my_region: this.in_my_region?.get_value() ? 1 : 0,
				sort_by: this.sort_by,
				sort_order: this.sort_order,
				filters: this.filter_group?.get_filters() || [],
				start,
				page_length: this.page_length,
			},
		});
		this.hotel = message.hotel;
		if (!append) this.listing_list = [];
		this.listing_list.push(...message.listings);
		this.loaded = this.listing_list.length;
		this.render();
		// Partnerships are between HAT and distributors: hotels just see their prices
		this.$summary.text(
			hat.profile.is_only("Hotel")
				? __("Prices for {0}.", [this.hotel])
				: this.hotel
				? __("Prices for {0}. Partner prices are shown where you have a partnership.", [
						this.hotel,
				  ])
				: __("Public prices. Choose a hotel to see its partner prices.")
		);
		this.$more.html(
			message.has_more
				? `<button class="btn btn-default btn-sm">${__("Load more products")}</button>`
				: ""
		);
	}

	get_view() {
		return VIEWS.includes(this.view_name) ? this.view_name : "grid";
	}

	// Draw the loaded listings in the chosen view; switching views needs no new request
	render() {
		const view = this.get_view();
		this.listings = {};
		this.listing_list.forEach((l) => (this.listings[l.name] = l));
		this.$grid.attr("class", `hat-mp-grid hat-mp-view-${view}`);
		if (!this.listing_list.length) {
			this.$grid.html(
				`<div class="hat-mp-empty text-muted">${__(
					"No products match these filters."
				)}</div>`
			);
			return;
		}
		const draw = { grid: "grid_html", supplier: "supplier_html", compact: "compact_html" }[
			view
		];
		this.$grid.html(this.listing_list.map((listing) => this[draw](listing)).join(""));
	}

	image_html(listing) {
		const image = listing.image
			? `<img src="${encodeURI(listing.image)}" alt="" loading="lazy">`
			: `<span>${frappe.utils.escape_html(frappe.get_abbr(listing.title || ""))}</span>`;
		return `<a class="hat-mp-image-link" href="${listing_url(
			listing.name
		)}" tabindex="-1">${image}</a>`;
	}

	// The listing's name; above it, the item it is an offer of when the names differ
	name_html(listing) {
		const esc = frappe.utils.escape_html;
		// the product (item) opens its profile with all its offers
		const item =
			listing.item_name && listing.item_name !== listing.title
				? `<a class="hat-mp-item" href="${hat.marketplace.product_url(
						listing.item
				  )}">${esc(listing.item_name)}</a>`
				: "";
		return `${item}<a class="hat-mp-name" href="${listing_url(listing.name)}">${esc(
			listing.title
		)}</a>`;
	}

	// "2 other offers": the product profile compares them all
	others_html(listing) {
		const count = listing.other_offers;
		if (!count) return "";
		return `<a class="hat-mp-others" href="${hat.marketplace.product_url(listing.item)}">${
			count === 1 ? __("1 other offer") : __("{0} other offers", [count])
		}</a>`;
	}

	lowest_rate(listing) {
		if (listing.rate === null || listing.rate === undefined) return null;
		return listing.tiers?.length
			? Math.min(...listing.tiers.map((t) => t.rate))
			: listing.rate;
	}

	headline_price_html(listing) {
		const lowest = this.lowest_rate(listing);
		if (lowest === null) {
			return `<div class="hat-mp-big-price text-muted">${__("Price on request")}</div>`;
		}
		const from = listing.tiers?.length
			? `<span class="hat-mp-from">${__("from")}</span> `
			: "";
		const was =
			!listing.tiers?.length && listing.rate < listing.price
				? ` <s class="text-muted small">${format_currency(listing.price, "ALL", 0)}</s>`
				: "";
		return `<div class="hat-mp-big-price">${from}${format_currency(
			lowest,
			"ALL",
			0
		)}${was}</div>`;
	}

	terms(listing) {
		return [
			__("per {0}", [__(listing.uom)]),
			listing.pieces_per_unit > 1 ? __("{0} pcs", [listing.pieces_per_unit]) : null,
			__("min. {0}", [listing.minimum_qty]),
			listing.lead_time_days ? __("{0} days", [listing.lead_time_days]) : null,
		]
			.filter(Boolean)
			.join(" · ");
	}

	distributor_html(listing) {
		const esc = frappe.utils.escape_html;
		const rating = listing.distributor_rating
			? `<span class="hat-mp-rating">★ ${(listing.distributor_rating * 5).toFixed(
					1
			  )}</span> · `
			: "";
		return `${rating}<a href="#" data-filter-distributor="${esc(listing.distributor)}"
			title="${esc(__("Show only {0}'s products", [listing.distributor_name]))}">${esc(
			listing.distributor_name
		)}</a>`;
	}

	status_pill(listing) {
		if (listing.availability !== "Available") {
			return `<span class="indicator-pill red">${__("Out of stock")}</span>`;
		}
		if (this.lowest_rate(listing) === null) {
			return `<span class="indicator-pill blue">${__("On request")}</span>`;
		}
		return `<span class="indicator-pill green">${__("In stock")}</span>`;
	}

	// Best price, the running discount, storage and dietary tags
	pills_html(listing) {
		const esc = frappe.utils.escape_html;
		return [
			listing.best_price
				? `<span class="indicator-pill green">${__("Best price")}</span>`
				: "",
			hat.marketplace.discount_html(listing.discount),
			listing.storage
				? `<span class="indicator-pill blue">${esc(__(listing.storage))}</span>`
				: "",
			...(listing.dietary_tags || []).map(
				(t) => `<span class="indicator-pill gray">${esc(__(t))}</span>`
			),
		]
			.filter(Boolean)
			.join(" ");
	}

	// Add to cart, or Request quote when there is no price; "" when the user can do neither
	action_html(listing, { small = false, label } = {}) {
		const esc = frappe.utils.escape_html;
		const size = small ? "btn-sm" : "";
		if (listing.availability !== "Available") return "";
		if (listing.rate === null && frappe.model.can_create("HAT Quote Request")) {
			return `<button class="btn btn-default ${size} hat-mp-btn" data-request-quotes="${esc(
				listing.name
			)}" title="${__("Ask all distributors of this category for a price")}">${__(
				"Request quote"
			)}</button>`;
		}
		if (hat.marketplace.can_order()) {
			return `<button class="btn btn-primary ${size} hat-mp-btn" data-add-listing="${esc(
				listing.name
			)}">${label || __("Add to cart")}</button>`;
		}
		return "";
	}

	// A: image-first grid
	grid_html(listing) {
		const esc = frappe.utils.escape_html;
		const pills = this.pills_html(listing);
		return `
			<div class="hat-mp-card hat-mp-tile" data-listing="${esc(listing.name)}">
				<div class="hat-mp-photo">
					${this.image_html(listing)}
					<div class="hat-mp-badge">${this.status_pill(listing)}</div>
				</div>
				<div class="hat-mp-body">
					<div class="text-muted small">${esc(__(listing.item_group))}</div>
					${this.name_html(listing)}
					<div class="small text-muted">${this.distributor_html(listing)}</div>
					${pills ? `<div class="hat-mp-pills">${pills}</div>` : ""}
					${this.headline_price_html(listing)}
					<div class="text-muted small">${esc(this.terms(listing))}</div>
					<div class="hat-mp-actions">
						${this.action_html(listing)}
						${this.others_html(listing)}
					</div>
				</div>
			</div>`;
	}

	// B: B2B supplier card
	supplier_html(listing) {
		const esc = frappe.utils.escape_html;
		const details = [
			__("MOQ {0}", [listing.minimum_qty]),
			listing.lead_time_days ? __("lead time {0} days", [listing.lead_time_days]) : null,
		]
			.filter(Boolean)
			.join(" · ");
		return `
			<div class="hat-mp-card hat-mp-wide" data-listing="${esc(listing.name)}">
				<div class="hat-mp-wide-row">
					<div class="hat-mp-photo">${this.image_html(listing)}</div>
					<div class="hat-mp-body">
						${this.name_html(listing)}
						<div class="text-muted small">${esc(__(listing.item_group))} · ${esc(__(listing.uom))}</div>
						<div class="hat-mp-pills">
							<span class="indicator-pill green">${frappe.utils.escape_html(hat.verification.badge())}</span>
							${listing.availability !== "Available" ? this.status_pill(listing) : ""}
							${this.pills_html(listing)}
						</div>
						<div class="small text-muted">${this.distributor_html(listing)}</div>
					</div>
					<div class="hat-mp-buy">
						${this.headline_price_html(listing)}
						<div class="text-muted small">${esc(details)}</div>
						${this.action_html(listing)}
						${this.others_html(listing)}
					</div>
				</div>
			</div>`;
	}

	// C: compact rows for repeat buying
	compact_html(listing) {
		const esc = frappe.utils.escape_html;
		const can_add =
			listing.availability === "Available" &&
			listing.rate !== null &&
			hat.marketplace.can_order();
		const price =
			listing.rate === null
				? `<span class="text-muted">${__("On request")}</span>`
				: `<b>${format_currency(
						listing.rate,
						"ALL",
						0
				  )}</b><span class="text-muted small"> / ${esc(__(listing.uom))}</span>`;
		const qty = can_add
			? `<div class="hat-mp-stepper">
					<button class="btn btn-default btn-xs" data-step="-1" aria-label="${__("Less")}">−</button>
					<input type="number" class="form-control input-xs hat-mp-qty" min="${esc(
						String(listing.minimum_qty || 1)
					)}" value="${esc(String(listing.minimum_qty || 1))}" aria-label="${__(
					"Quantity"
			  )}">
					<button class="btn btn-default btn-xs" data-step="1" aria-label="${__("More")}">+</button>
				</div>`
			: "<div></div>";
		const others = this.others_html(listing);
		return `
			<div class="hat-mp-card hat-mp-row-card" data-listing="${esc(listing.name)}">
				<div class="hat-mp-row">
					<div class="hat-mp-thumb">${this.image_html(listing)}</div>
					<div class="hat-mp-row-title">
						<a class="hat-mp-name" href="${listing_url(listing.name)}">${esc(listing.title)}</a>
						<div class="text-muted small">${esc(__(listing.item_group))} · ${this.distributor_html(listing)}${
			others ? ` · ${others}` : ""
		}</div>
					</div>
					<div class="hat-mp-row-price">${price}</div>
					${qty}
					<div class="hat-mp-row-action">${
						listing.availability !== "Available"
							? this.status_pill(listing)
							: this.action_html(listing, { small: true, label: __("Add") })
					}</div>
				</div>
			</div>`;
	}
}

frappe.dom.set_style(`
	/* The filter area as on a Frappe list: fields wrap on the left, Filter and sort stay on the right */
	#page-hat-marketplace .page-form { display: flex; flex-wrap: nowrap; align-items: flex-start; gap: var(--margin-sm); }
	#page-hat-marketplace .hat-mp-fields { flex: 1 1 auto; flex-wrap: wrap; align-items: center; gap: var(--margin-sm) 0; min-width: 0; }
	#page-hat-marketplace .hat-mp-fields > .frappe-control { flex: 1 1 130px; max-width: 200px; width: auto; }
	#page-hat-marketplace .hat-mp-fields > .frappe-control[data-fieldname="search"] { flex-basis: 180px; max-width: 240px; }
	#page-hat-marketplace .hat-mp-fields > .frappe-control[data-fieldtype="Check"] { flex: 0 0 auto; max-width: none; }
	#page-hat-marketplace .hat-mp-fields > .frappe-control[data-fieldtype="Check"] .checkbox { margin: 0; white-space: nowrap; }
	.hat-mp-filter-section { flex: 0 0 auto; gap: var(--margin-sm); align-items: center; }
	@media (max-width: 767px) {
		#page-hat-marketplace .page-form { flex-wrap: wrap; }
		.hat-mp-filter-section { margin-left: auto; }
	}

	.hat-marketplace { padding: var(--padding-md); }
	.hat-mp-summary { margin-bottom: var(--margin-md); }
	.hat-mp-more { text-align: center; margin-top: var(--margin-md); }
	.hat-mp-empty { padding: var(--padding-lg); }
	.hat-mp-grid { display: grid; gap: var(--margin-md); }
	.hat-mp-card {
		background: var(--card-bg);
		border: 1px solid var(--border-color);
		border-radius: var(--border-radius-lg);
		overflow: hidden;
		min-width: 0;
	}
	.hat-mp-name { display: block; font-weight: 600; color: var(--heading-color); line-height: 1.3; }
	a.hat-mp-name:hover { text-decoration: underline; }
	.hat-mp-image-link { display: flex; align-items: center; justify-content: center; width: 100%; height: 100%; }
	.hat-mp-rating { color: var(--yellow-600, #d97706); }
	.hat-mp-photo, .hat-mp-thumb {
		background: #fff;
		display: flex; align-items: center; justify-content: center;
		position: relative; overflow: hidden;
		color: var(--text-muted); font-weight: 600;
	}
	.hat-mp-photo img, .hat-mp-thumb img { max-width: 100%; max-height: 100%; object-fit: contain; }
	.hat-mp-big-price { font-size: var(--text-xl); font-weight: 600; color: var(--heading-color); margin-top: var(--margin-xs); }
	.hat-mp-big-price.text-muted { font-size: var(--text-base); color: var(--text-muted); }
	.hat-mp-from { font-size: var(--text-sm); font-weight: 400; color: var(--text-muted); }

	.hat-mp-pills { display: flex; flex-wrap: wrap; gap: var(--padding-xs); }
	/* long pills (a discount with its end date and units left) wrap inside the pill */
	.hat-mp-pills .indicator-pill { height: auto; white-space: normal; line-height: 1.4; padding-top: 2px; padding-bottom: 2px; }
	.hat-mp-item { display: block; font-size: var(--text-sm); color: var(--text-muted); }
	.hat-mp-item:hover { color: var(--text-color); text-decoration: underline; }
	.hat-mp-others { font-size: var(--text-sm); }

	/* A: grid */
	.hat-mp-view-grid { grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); }
	.hat-mp-tile { display: flex; flex-direction: column; }
	.hat-mp-tile .hat-mp-photo { height: 180px; padding: var(--padding-md); border-bottom: 1px solid var(--border-color); }
	.hat-mp-badge { position: absolute; top: var(--padding-sm); left: var(--padding-sm); }
	.hat-mp-tile .hat-mp-body { padding: var(--padding-md); display: flex; flex-direction: column; gap: 2px; flex: 1; }
	.hat-mp-actions { margin-top: auto; padding-top: var(--padding-sm); display: flex; flex-direction: column; gap: var(--padding-xs); }
	.hat-mp-actions .hat-mp-btn { width: 100%; }

	/* B: supplier cards */
	/* as many cards per row as fit at 440px or more each */
	.hat-mp-view-supplier { grid-template-columns: repeat(auto-fill, minmax(min(440px, 100%), 1fr)); }
	.hat-mp-wide { container-type: inline-size; }
	.hat-mp-wide-row { display: grid; grid-template-columns: 110px minmax(0, 1fr) 150px; height: 100%; }
	.hat-mp-wide .hat-mp-photo { padding: var(--padding-sm); border-right: 1px solid var(--border-color); min-height: 120px; }
	.hat-mp-wide .hat-mp-photo img { max-height: 100px; }
	.hat-mp-wide .hat-mp-big-price { font-size: var(--text-lg); }
	.hat-mp-wide .hat-mp-body { padding: var(--padding-sm) var(--padding-md); display: flex; flex-direction: column; gap: var(--padding-xs); }
	.hat-mp-buy {
		padding: var(--padding-sm) var(--padding-md);
		border-left: 1px solid var(--border-color);
		display: flex; flex-direction: column; justify-content: center; gap: var(--padding-xs);
	}
	.hat-mp-buy .hat-mp-big-price { margin-top: 0; }
	/* a card squeezed below 440px puts the price and button under the details */
	@container (max-width: 439px) {
		.hat-mp-wide-row { grid-template-columns: 96px minmax(0, 1fr); }
		.hat-mp-buy { grid-column: 1 / -1; border-left: 0; border-top: 1px solid var(--border-color); }
	}

	/* C: compact list */
	.hat-mp-view-compact { grid-template-columns: 1fr; gap: 0; border: 1px solid var(--border-color); border-radius: var(--border-radius-lg); overflow: hidden; }
	.hat-mp-view-compact .hat-mp-card { border: 0; border-radius: 0; }
	.hat-mp-view-compact .hat-mp-card + .hat-mp-card { border-top: 1px solid var(--border-color); }
	.hat-mp-row {
		display: grid;
		grid-template-columns: 48px minmax(0, 1fr) 140px 130px 100px;
		gap: var(--padding-md);
		align-items: center;
		padding: var(--padding-sm) var(--padding-md);
	}
	.hat-mp-thumb { width: 48px; height: 48px; border: 1px solid var(--border-color); border-radius: var(--border-radius); padding: 3px; }
	.hat-mp-row-price { white-space: nowrap; }
	.hat-mp-stepper { display: flex; align-items: center; gap: 4px; }
	.hat-mp-stepper .hat-mp-qty { width: 56px; text-align: center; padding: 0 4px; }
	.hat-mp-row-action { text-align: right; }
	.hat-mp-row-action .hat-mp-btn { width: 100%; }

	@media (max-width: 768px) {
		.hat-mp-row { grid-template-columns: 48px minmax(0, 1fr) auto; }
		.hat-mp-row .hat-mp-stepper, .hat-mp-row .hat-mp-row-action { grid-column: 2 / -1; }
		.hat-mp-row .hat-mp-row-action { text-align: left; }
	}
`);
