# Hotel navigation: listing profile and product profile

Status: built on `hotel_listing_navigation`, awaiting HAT review · Follows [listing-facts-insights.md](listing-facts-insights.md)

## Goal

A hotel sees only two kinds of pages for what it buys: the **listing profile** (one distributor's offer) and the **product profile** (the product with all its offers). Whatever a hotel clicks, a listing or a product, opens one of these two read-only pages, never a form. *Product* and *item* mean the same thing (ERPNext Item).

## The two pages

Both live on the existing page `/desk/hat-product/<code>`:

| URL | Opens |
|---|---|
| `/desk/hat-product/<listing code>` (LST-…) | **Listing profile**: the profile (pictures, price for the hotel, discount, variant, facts, allergens, certificates, documents, distributor), then the other offers for the same product and more listings of the category. Unchanged, except for the link to the product. |
| `/desk/hat-product/<item code>` | **Product profile** (new): the product's picture, name, category and description; how many offers there are and the lowest price; the variants on offer as filter chips (Brand, Type, Weight…); all its offers in one table (picture, listing name, variant, distributor and rating, price for the hotel, minimum, lead time, Add to cart); Request quote; more listings of the category. |

Until now an item code opened the item's best listing; it now opens the product profile.

**Variant chips:** each attribute that differs between offers (including Brand) shows its values as chips. Choosing chips narrows the table to the offers with those values, as an AND across attributes. Choosing a chip again clears it.

## Links between them

- **Marketplace card:** the picture and the listing name open the listing profile. The product name above it, and "N other offers", open the product profile.
- **Listing profile:** the breadcrumb is *Marketplace › Category › Product*. The product opens the product profile, and the category opens the marketplace filtered on it. "Other offers for {product}" also links to the product profile.
- **Product profile:** each offer's listing name opens its listing profile. The breadcrumb is *Marketplace › Category*.

## Rules for hotel users

These rules apply to users who are only *Hotel* (not HAT Staff or System Manager):

1. Opening a **HAT Listing** form (from a link field, a cart or order line, a notification or a typed URL) opens its listing profile instead.
2. Opening an **Item** form opens its product profile instead.
3. The **Listings** and **Items** lists (sidebar) stay as they are; clicking a row opens its profile under rules 1 and 2.
4. The form isn't kept in the browser history, so Back doesn't bounce into it again.
5. A listing a hotel can't see (unpublished, or from a distributor that isn't verified) opens its product profile with the note "This offer is no longer on the marketplace", if the product still has offers. Otherwise the page says the product isn't on the marketplace and links back to it.

These rules only change where the hotel lands. Permissions are unchanged: hotels could already read published listings, items and their prices.

Distributors and HAT staff keep the forms. Both profile pages and the listing form's Profile tab still work for them as a preview.

**Workspace:** hotel and distributor users always stay in the Hatix workspace. On Frappe 16 (the dev server) the sidebar would otherwise switch to another workspace when a page isn't linked from Hatix (a product profile, a notification), so HAT keeps the Hatix sidebar for them. Frappe 17 keeps the workspace in the URL (`/desk/hatix/…`).

**Only Hatix** (2026-12-01, branch `hatix_only_navigation`): hotel and distributor users (without HAT Staff or System Manager) see no other app or workspace.
- `/desk`, the logo and the desktop open the Hatix workspace. On Frappe 16 the desktop used to show ERPNext's icons (Organization, Accounting, Buying, Selling, Stock…), because each of those sidebars links to something they may open, such as Customer or Item.
- The desk is sent only the Hatix workspace, sidebar and icon. Another workspace's address (`/desk/selling`, `/desk/home`, `/desk/build`) opens Hatix, or *Page not found* once Frappe no longer knows the workspace. A private workspace opens Hatix too.
- They can't add, change or delete workspaces (public or private), sidebars, desktop icons or the desktop layout, and they can't read any workspace or sidebar but Hatix. Frappe gives every desk user ("Desk User") these rights, so HAT refuses them on the server, not only in the desk. The desk doesn't offer the buttons either.
- Otherwise this changes navigation only: their roles and HAT's permission rules decide what they may read and write.

## Acceptance criteria

1. As a hotel, `/desk/hat-listing/<listing>` lands on `/desk/hat-product/<listing>`, and `/desk/item/<item>` lands on `/desk/hat-product/<item>`. The Listings and Items lists open, and a row opens its profile. Back goes to the page before.
2. The product profile lists every published offer of the product, and the chips narrow it.
3. On a card, the product name and "N other offers" open the product profile; the picture and listing name open the listing profile.
4. The listing profile's breadcrumb opens the product profile and the category on the marketplace.
5. An unpublished listing's old link shows its product profile with the note.
6. A distributor or HAT staff user still opens the forms.
7. As a hotel or a distributor, `/desk` opens the Hatix workspace and no other app, workspace or desktop icon is offered; `/desk/selling` doesn't show Selling. Creating a workspace (from the desk or the API) is refused. HAT staff still get the desktop and every workspace, and can still edit them.
