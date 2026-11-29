# Listing facts, documents, listing marketplace, insights and completeness

Status: built on `review_product_variant`, awaiting HAT review · Follows [listing-variants.md](listing-variants.md)

## Goal

The distributor does their marketing on the HAT Listing. This adds the facts hotels need before buying (allergens, storage, pack, origin, barcode) and the documents they ask for (data sheets). The marketplace now shows **listings** instead of items, so every view and order belongs to one listing. Each listing gets **Insights** (views, carts, orders) and a **completeness** score that tells the distributor what's missing.

## 1. Product facts (new tab "Facts")

| Field | Type | Shown for |
|---|---|---|
| Pieces per Unit (`pieces_per_unit`) | Int, e.g. 48 in a box | all |
| Country of Origin (`country_of_origin`) | Link Country | all |
| Barcode (`barcode`) | Data. GTIN-8, 12, 13 or 14, check digit validated | all |
| Storage (`storage`) | Select: Frozen, Chilled, Ambient | food |
| Shelf Life (Days) (`shelf_life_days`) | Int | food |
| Contains (`allergens`) | Table MultiSelect → HAT Allergen (the 14 EU allergens, kept by Hatix) | food |
| May Contain Traces (`may_contain`) | Table MultiSelect → HAT Allergen | food |
| Contains None of the 14 Allergens (`no_allergens`) | Check | food |
| Dietary (`dietary_tags`) | Table MultiSelect → HAT Dietary Tag (Vegan, Vegetarian, Gluten-free, …) | food |

- **Food or chemical** comes from the category. Item Group gets a field **HAT Product Kind** (Food / Chemical). A category inherits it from its nearest parent that has one. Setup sets *Ushqim & Pije* = Food and *Kimikate & Detergjente* = Chemical, only when they're empty. The listing keeps the result in `product_kind` (hidden), refreshed on every save.
- Rules:
  - An allergen can't be both in Contains and May Contain.
  - "Contains none" can't be ticked together with allergens.
  - The food fields are cleared on a non-food listing.
  - Pieces per unit and shelf life can't be negative.

## 2. Documents (Facts tab, section "Documents")

- **Technical Data Sheet** (`data_sheet`): Attach, for every listing.
- **Safety Data Sheet** (`safety_data_sheet`): Attach, for chemicals only.

Both must be PDF or an image. Hotels open them from the profile; they're private files and hotels can read them because they can read the published listing.

## 3. The marketplace shows listings

- `get_marketplace` returns **listings**, one card each, with `item_name` and `other_offers` (how many other visible listings the same item has). Each listing is priced for the hotel as before.
- **Order:** most complete first, then title.
- **Search** matches the listing title, listing code, item name, item code and brand.
- **New filters:** **Dietary** (has the tag) and **Free From** (declares its allergens, i.e. has rows or "contains none", and the allergen is in neither Contains nor May Contain).
- **Cards** show the listing's picture and title, its own price, discount, storage pill, and a link "N other offers" to the comparison.
- **The product page** (`/desk/hat-product/<listing>`) now opens a **listing**:
  - its profile at the top;
  - "Other offers for {item}", which lists the other listings of the same item, each opening its own page;
  - more listings of the same category.
  - An item code in the URL (old links) opens the item's best listing.

## 4. Insights (new tab "Insights", not shown to hotels)

- The listing page records a **view** when a hotel user opens it. It's stored in **HAT Listing View**: one row per listing, user and day, with a count. Only HAT Staff and System Managers can read the raw rows.
- `get_listing_insights(listing)` returns the last 30 days:
  - views;
  - hotels that viewed;
  - carts (order requests with the listing, any status);
  - orders (sent or later);
  - units ordered;
  - conversion (orders ÷ hotels that viewed).

  Only counts are returned: no hotel names. Hotels are refused.

## 5. Completeness (Insights tab, and the `completeness` Percent field)

Counted on every save; the form shows what's missing.

| Check | Applies to |
|---|---|
| Main picture | all |
| At least one gallery picture | all |
| Description of 100 characters or more | all |
| Lead time | all |
| Country of origin | all |
| Technical data sheet | all |
| Barcode, Pieces per unit | food and chemicals |
| Storage, Shelf life, Allergens declared | food |
| Safety data sheet | chemicals |

Score = checks done ÷ checks that apply, as a percent. The marketplace sorts on it.

## Acceptance criteria

1. A food listing shows the Facts fields. A cleaning product shows the safety data sheet instead of allergens and storage.
2. A wrong barcode, or an allergen in both Contains and May Contain, can't be saved.
3. Hotels see the facts and documents on the listing profile (form tab, product page).
4. The marketplace has one card per published listing. Search finds a listing by title, code, item or brand. Free From and Dietary filter correctly.
5. Opening a listing as a hotel adds a view. The distributor sees the 30-day numbers on Insights; a hotel can't call insights.
6. Completeness changes when a check is done, and the form lists what's missing.
