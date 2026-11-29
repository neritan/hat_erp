# Listing tabs: Price, Variant, Gallery, Certifications

Status: built on `review_product_variant`, awaiting HAT review · Background: [product-variants/analysis.md](../product-variants/analysis.md) (version C)

## Goal

A distributor's listing becomes the **variant** of an **item** (a product family such as *Brioche*). The listing form gets tabs, so the offer, the variant, its pictures and its certificates each have their own place, and hotels can see the certificates before they order.

## Form layout

| Tab | Fields |
|---|---|
| **Details** | Product (`item`), Title, Distributor, Category, Availability, Published, Description |
| **Price** | Price Type, Price, Currency, Unit (`uom`), Minimum Order Quantity, Delivery Lead Time, Price by Quantity, Discount |
| **Variant** | Brand, Attributes (`attribute_values`), and the values other listings of the product already use |
| **Gallery** | Main Picture (`image`), More Pictures (`gallery`) |
| **Certifications** | Certificates (`certifications`) |

## Variant

Variants are defined on the listing, not on the Item. The Item stays a plain product (*Brioche*); a listing with attribute values is one variant of it:

- **Code and name**: the listing's own code (LST-…) is the variant's code, and its Title is the variant's name. Left as it is, the title becomes the brand, the item name and the attribute values, for example *Ronnefeldt Tea Bags Earl Grey* or *Brioche Burger Plus 92 g*, and follows them when they change; once the distributor writes their own title, it is kept.
- **Brand**: the producer (Ronnefeldt, Nurellari), not the distributor. A link to ERPNext's Brand list; a distributor can add a missing brand from the field. It is part of the variant: the same attribute values under two brands are two variants. Hotels see it on the product page.
- **Attributes**: the distributor adds a row per attribute that makes the offer different (Type, Weight, Flavour…) and types its value. The attribute names come from a shared English list (ERPNext *Item Attribute*, starter list in the app) that Hatix keeps, so everyone says *Weight*, not *Pesha*. The values are free text; when a value matches one another listing of the same product already uses (*92 G* vs *92 g*), that spelling is used, so the same variant from two distributors can be compared. Numeric attributes must be in their range. The form shows the values already used for the product.
- **One listing per distributor and variant**: the same distributor can't list the same product with the same brand and attribute values twice. A listing without attributes is the product itself, and also counts once.

ERPNext variant Items (`variant_of` set) can't be chosen: variants live on the listing.

## Unit

The **Unit** is now editable on the listing. It is copied from the item's unit while empty, and the listing's unit wins everywhere: cart, order request, marketplace.

## Discount

A discount for every hotel, set by the distributor in the Price tab: **Discount %**, **Starts On** (today if empty), **Ends On**, and **For the First … Units**.

- It needs an end: a date, a number of units, or both. It ends on whichever comes first.
- **Units** count what hotels ordered with the discount since it started, in orders sent to the distributor (Sent, Quoted, Accepted, Delivered, Completed). Drafts in a cart, rejected and cancelled orders don't count.
- An order line gets the discount only if all its units fit in what is left; otherwise it gets the normal price. Each line keeps the discount it got (`listing_discount`).
- **Best of the two**: a hotel with a partnership gets the bigger of its partnership discount and the listing discount, never both. Lines priced by the partnership don't use up discounted units.
- It applies to Fixed Price and Price on Quantity (on the range price); not to Price on Request.
- Draft orders are re-priced on every save and once more when sent, with today's date, so a discount that ended while the order sat in the cart isn't kept; the hotel is told.
- The listing form shows whether the discount is running and how many units are left; the product page shows *10% off · until … · 120 left* on the offer.

## Gallery

- **Main Picture**: the listing's picture, copied from the item while empty. Shown on the marketplace as today.
- **More Pictures**: up to 10 extra pictures, each with an optional caption. Shown on the product page next to the main picture.

## Certifications

Certificates prove what a product is: organic, HACCP, Halal, CE marking, and so on. Hotels ask for them, especially for food and for equipment.

**HAT Certification** (new master, maintained by Hatix): name, issuing body, logo, website, description, disabled. It ships with a starter list. Distributors and hotels can read it; only Hatix staff can add to it, so the names stay consistent and a hotel can rely on a badge meaning the same thing everywhere.

**Certificates on the listing** (table `certifications`, one row per certificate):

| Field | Rule |
|---|---|
| Certification | Required, from HAT Certification; once per listing |
| Certificate Number | Optional |
| Valid Until | Optional; empty means it doesn't expire |
| Document | The certificate (PDF or picture). Hotels who can see the listing can open it. |
| Verified by Hatix | Only Hatix staff can tick it. It is cleared again when the distributor changes the number, the date or the document. |

How hotels see them:

- The product page shows each offer's certificates as badges, with the logo, a link to the document, and a tick when Hatix verified it.
- Expired certificates (Valid Until before today) are not shown to hotels. The distributor gets a warning when saving a listing with an expired certificate.
- `get_marketplace` and `get_product` return each offer's valid certificates, so the cards can show them and a certification filter can follow.
- The marketplace search also matches a listing's title (variant name) and code. A product found by its own name shows all its offers; one found only through a listing shows the matching listings. Each card shows its main listing's title under the item name.
- **Profile tab** (last tab of HAT Listing): a read-only card of the saved listing as hotels see it: pictures and gallery, title, stock, price for the hotel (tiers, discount), variant (brand, attributes), ordering (unit, minimum, lead time, category, code), distributor (rating, regions, minimum order value), valid certificates and description. No fields of its own. Hotels open the listing on this tab; distributors and HAT staff get it as a preview, with a note while the listing is unpublished. On the product page, each offer's listing name opens the same card in a pop-up, with Add to cart. Served by `get_listing_profile`, which reads the listing with the user's permissions.

## Not in this step

- The product page variant picker and one marketplace card per item. They come with the conversion of the catalogue (see the analysis).
- A marketplace filter by certification.
- Expiry reminders to distributors.

## Acceptance

1. Every attribute row needs an attribute from the list and a value; the value takes the spelling other listings of the product use, and the title is built from the values unless the distributor wrote one.
2. A distributor can't list the same variant twice.
3. A listing without attributes is the product itself, as before.
4. The unit can be changed on the listing and is used on the order request line.
5. A listing accepts at most 10 extra pictures.
6. A distributor can add certificates but can't tick *Verified by Hatix*; changing a verified certificate clears the tick.
7. Hotels see only certificates that haven't expired, on published listings they can see.
8. A discount can't be saved without an end date or a number of units, and stops on whichever comes first.
9. Only units in sent orders count; an order whose units don't all fit gets the normal price.
10. A partner hotel gets the bigger of the two discounts; partnership-priced lines don't use up units.
