# HAT Specs

## Features
| Feature | Spec | Status |
|---|---|---|
| Connect MVP: directory, order requests, partnerships, ratings | [connect-mvp.md](connect-mvp.md) | built — awaiting HAT review |
| Marketplace: distributor listings, hotel ordering | [marketplace.md](marketplace.md) | built — awaiting HAT review |
| Quote Requests: hotels ask, distributors send sealed quotes, award per line | [quote-requests.md](quote-requests.md) | built — awaiting HAT review |
| Hotel Cart: review marketplace orders by distributor, place them in one go | [hotel-cart.md](hotel-cart.md) | built — awaiting HAT review |
| Price on Quantity: volume price ranges on listings | [quantity-pricing.md](quantity-pricing.md) | specified — building on `feat/quantity-pricing` |
| Listing tabs: Price, Variant, Gallery, Certifications | [listing-variants.md](listing-variants.md) | built on `review_product_variant` — awaiting HAT review |
| Listing facts, documents, listing marketplace, insights, completeness | [listing-facts-insights.md](listing-facts-insights.md) | built on `review_product_variant` — awaiting HAT review |
| Hotel navigation: listing profile and product profile | [hotel-navigation.md](hotel-navigation.md) | built on `hotel_listing_navigation` — awaiting HAT review |
| Website: public pages, join requests, contact | [website.md](website.md) | built on `hatix_website` — awaiting HAT review |
| Desk theme: the website's look inside the app | [desk-theme.md](desk-theme.md) | building on `hatix_desk_theme` |
| Commission model: rate per category, agreed rates and reductions per distributor, reduction by order amount | [commission.md](commission.md) | built on `HAT-126-Hatix-Commission-Model` — awaiting HAT review |
| Verified by HATix: application, staff review, yearly renewal | [verification.md](verification.md) | built on `HAT-131-Verified-by-HAT-application-review-and-yearly-renewal` — awaiting HAT review |
| Distributor contracts: templates, DocuSign or uploaded signature, terms in force, sell only with an active contract | [contracts.md](contracts.md) | specified — building on `HAT-134-Distributor-contracts-with-DocuSign-signing` |

## Decisions log
| Date | Decision |
|---|---|
| 2026-10-01 | Hotels = ERPNext Customer (group "Hotel"); Distributors = ERPNext Supplier (group "Distributor") |
| 2026-10-01 | HAT staff, distributors and hotels all use the system |
| 2026-10-01 | "Connect" = directory + ordering/RFQ + contracts/partnerships; more to define together |
| 2026-10-01 | HAT earns from connections; model to be decided |
| 2026-10-01 | Hotels: geolocation and stars matter; distributors: categories, delivery coverage, rating by hotels |
| 2026-10-01 | Product tree from "Pema e produkteve ERP.doc" → `docs/product_categories.md` |
| 2026-10-09 | Marketplace: distributors list available items, hotels order them; desk UI; public + partner price; no listing approval (verified distributors only); Available/Out of Stock |
| 2026-10-09 | Marketplace prices in ALL only; listings shown to all hotels regardless of coverage (coverage = optional filter) |
| 2026-10-09 | Every registered party is a HAT partner → commission on every order; coefficient TBD (HAT Settings, default 0) |
| 2026-10-09 | Future: price per hotel, EUR, maybe a web portal |
| 2026-10-09 | Marketplace shows products (ERPNext Item); one product can be offered by several distributors (HAT Listing = offer) |
| 2026-10-09 | Distributors can add missing products themselves; HAT staff merge duplicates |
| 2026-10-09 | Quote Requests: visible to verified distributors with matching categories; quotes sealed; award per product line; hotel name visible |
| 2026-10-23 | Hotel cart: shared per hotel; distributor minimum order only warns; Place Order sends to all distributors at once (plus *Order only this*) |
| 2026-11-16 | Listings get a third price type, Price on Quantity: rows of From quantity + price per unit; the whole quantity gets the price of its range; partnership discount on top |
| 2026-11-16 | Marketplace: filter by distributor; search matches products only (name or code), not distributor names |
| 2026-11-28 | Version C: the item is the product family, the distributor's listing is the variant (its code and title, unit, attribute values); variants are defined on the listing, not on the Item; attribute names from a shared English list kept by Hatix, values typed by distributors |
| 2026-11-28 | Listing unit has priority over the item's unit |
| 2026-11-28 | Certifications: Hatix keeps the list (HAT Certification); distributors attach certificates to listings; only Hatix verifies; hotels see valid ones |
| 2026-11-28 | Brand is a field of the listing (ERPNext Brand), not an attribute; it is part of the variant; distributors may add a missing brand |
| 2026-11-28 | Listing discount for every hotel: ends on a date or after N units ordered (sent orders), whichever first; a partner hotel gets the better of partnership and listing discount |
| 2026-11-29 | The distributor does their marketing on the HAT Listing: product facts (pack, origin, barcode; for food storage, shelf life, 14 EU allergens, dietary tags) and documents (technical data sheet; safety data sheet for chemicals) |
| 2026-11-29 | The marketplace shows listings, not items: one card per listing, most complete first; the listing page compares the other listings of the same item |
| 2026-11-29 | Listing insights (views by hotels, carts, orders, units, 30 days) for distributors and Hatix, counts only; listing completeness score, used for marketplace order |
| 2026-11-29 | Hotels see only read-only profiles: the listing profile and the product profile (product = item, all its offers with variant chips); listing and item forms redirect hotels to them (the lists stay; a row opens the profile) |
| 2026-11-29 | Website inside the HAT app: marketing pages + join requests approved by HAT staff; Albanian first with an English switch; style of neritan.tech; no prices or listings in public |
| 2026-12-01 | Desk theme from the website for every user (light mode): Geist, slate greys, gradient primary buttons; dark mode stays Frappe's |
| 2026-12-11 | Commission is paid by the distributor and computed on amounts without VAT (listing prices are without VAT) |
| 2026-12-11 | Commission rate per product category (Item Group, inherited down the tree), set in Hatix Settings → Commission; a rate agreed per distributor and category in the distributor's Commission tab wins |
| 2026-12-11 | Large orders get a lower rate: Hatix Settings rows "from order amount → coefficient"; rate × (1 − coefficient), e.g. 8% with 0.09 → 7.28%; also applies to agreed distributor rates |
| 2026-12-11 | A distributor can also have its own reductions by order amount (Commission tab); when it has any, they replace Hatix Settings' reductions for its orders |
| 2026-12-11 | Distributors see the commission on every own order and their agreed rates (read-only); hotels see none |
| 2026-12-11 | Partnership commission terms stay as they are for now; how they combine with category rates is decided later |
| 2026-12-12 | Every in-app notification (orders, quotes, reviews, join requests, contact messages) is also emailed from noreply@hatix.al through the Google Workspace SMTP relay, unless the user turned email notifications off |
| 2026-12-14 | Verified by HATix: distributors apply with documents, HAT staff approve against a checklist (NIPT, documents, site visit, fee paid before review); badge expires yearly, grace days in Hatix Settings (default 30, 0 = none); badge name configurable in Hatix Settings (default *Verified by HATix*); today's verified (test) distributors get one year |
| 2026-12-14 | Verification requests need no documents to be sent; HAT staff judge the documents when they review |
| 2026-12-16 | Distributor contracts: contract holds the commission terms; no active contract = can't sell (switch in Hatix Settings, starts off); DocuSign or uploaded signed PDF; templates in Hatix; end date + reminders; distributors read-only |
