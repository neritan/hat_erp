# Product variants: catalogue analysis

Status: draft for review · Branch `review_product_variant` · Data: the 349 active products and 318 offers copied from dev on 2026-11-27

## The idea (version C)

Today every flavour, size or colour is a separate product, with its own card on the marketplace. In version C:

- **An item** is a product family, for example **Brioche**. It holds the name, category, picture and description. In ERPNext it stays a plain Item: the variants are defined on the listings, not on the Item.
- **A variant** is what a hotel actually orders, for example *Brioche, Burger Plus, 92 g*. It lives on the distributor's **HAT Listing**, whose own code (LST-…) and title are the variant's code and name, with the unit (UOM) and attribute values, next to the price, minimum quantity and availability it has today.
- **The brand is a field of the listing, not part of the product name.** An item is generic (*Red Wine*, *Tea Bags*, *Hotel Door Lock*), and the producer is the listing's **Brand**. Two producers' wines are then one product on the marketplace, and the hotel compares them side by side.
- **The marketplace shows one card per item.** The product page has a variant picker built from the attribute values of the item's listings. When two distributors' listings have the same attribute values, they are the same variant, and the hotel sees both offers for it.

## HAT Listing fields

The listing becomes the variant. New or changed fields:

| Field | Type | Rule |
|---|---|---|
| `item` | Link Item | Now the item (product family), for example *Brioche*. For a product without variants, it is that product, as today. |
| `name` | LST-##### | The variant's code. No separate code field. |
| `title` | Data | The variant's name as hotels see it, for example *Brioche Burger Plus 92 g*. Left as it is, it becomes the item name plus the attribute values; the distributor can write their own. |
| `uom` | Link UOM | **The listing's unit has priority over the item's unit.** It is copied from the item's `stock_uom` only while empty (`fetch_if_empty`), and the distributor can change it. Cart, order and quote lines take the unit from the listing. |
| `attribute_values` | Table *HAT Listing Attribute* (`attribute`, `attribute_value`) | One row per attribute that makes the offer different, each with a value. Attribute names from a shared list (ERPNext *Item Attribute*); values typed by the distributor, spelled like other listings of the product. |

Rules:

- The one-offer-per-product rule becomes **one listing per distributor and variant**: the same distributor can't list the same item with the same attribute values twice.
- No ERPNext variant Items are created. Variants exist only as listings, so there is no `variant_of` and none of ERPNext's variant rules (same unit as the item, one Item per combination) apply.
- Attribute names and values are in English.

## Result in numbers

| | Count |
|---|---|
| Active products today | 349 |
| Proposed items (product families) | **78** |
| Products that become variants (listings on a family item) | **347** |
| Products that stay single (no variants) | 2 |
| Marketplace cards after the change | 78 + 2 = **80** (from 349) |

The full mapping, one row per current product, is in [variant-families.csv](variant-families.csv). Its columns match the new listing fields, so it is also the input for the conversion script:

| Column | Meaning |
|---|---|
| `item` | The item (product family) the listing will point to |
| `item_group`, `attributes` | The item's group and the attributes its variants use |
| `current_item` | Today's Item code |
| `listing`, `distributor` | Today's offer for it (empty when there is none) |
| `title`, `uom`, `attribute_values` | The values for the listing fields. `title` is today's product name for now; the conversion can let it be rebuilt from the attribute values. |
| `description` | A new listing description, filled only where today's name holds the description (for now BUZZTER). |
| `check` | Rows that need a decision |

## Attributes used

The names are ERPNext *Item Attribute* records, created by the app. Values are typed on each listing; here they are translated to English, except product and pasta names (Ravioli, Tagliatelle, ZEO Burger) and labels.

| Attribute | Example values |
|---|---|
| Type | Burger Plus, Rustic, Margherita |
| Line | Hotels, Gran Croissant, French |
| Filling | Cream, Chocolate, Ricotta and Spinach |
| Flavour | Earl Grey, Pistachio, Mango |
| Fruit | Lemon, Peach, Kiwi |
| Weight | 55 g, 1.8 kg |
| Size | Full / Half, 150 ml / 450 ml |
| Length | 140 cm |
| Colour | Black, White, Blue |
| Scent | Oud, Lavender Island |
| Model | Airfresh, Prague, Luxury Lock |
| Label | LAVARDAR, SERINA, ARRABON (wine, spirits) |
| Shape | Red Stars, Coloured Triangles |
| Kit | Starter Kit MSP 15 L |
| Connection | IP, analog, Wi-Fi |
| Material | Bamboo |
| Prongs | 80, 100, 120 |
| Packaging | 30 g tin, 6 × 25 bags |

## Proposed families

| Item | Group | Variants | Attributes | Distributor | Note |
|---|---|---|---|---|---|
| Brioche | Brumëra & Bukë | 6 | Type / Weight | Ed Frozen |  |
| Burger Bun | Brumëra & Bukë | 2 | Type / Weight | Ed Frozen | Could join Brioche if HAT prefers one 'Burger bun' family for all buns. |
| Bao Bun | Brumëra & Bukë | 2 | Type / Weight | Ed Frozen |  |
| Baguette | Brumëra & Bukë | 8 | Type / Size / Weight | Ed Frozen | HAT-FB-0030 and HAT-FB-0032 are the same product (Half Baguette 140 g): merge before converting. |
| Sourdough Bread | Brumëra & Bukë | 4 | Type / Weight | Ed Frozen |  |
| Country Loaf | Brumëra & Bukë | 3 | Type / Weight | Ed Frozen |  |
| Bread Roll | Brumëra & Bukë | 6 | Type / Weight | Ed Frozen |  |
| Sobrebo | Brumëra & Bukë | 3 | Colour | Ed Frozen |  |
| Ciabatta | Brumëra & Bukë | 2 | Type | Ed Frozen |  |
| Bagel | Brumëra & Bukë | 1 | Type | Ed Frozen | One variant today; other bagels (plain, sesame) join it. |
| Focaccia | Brumëra & Bukë | 1 | Type / Weight | Ed Frozen | One variant today. |
| Sandwich | Brumëra & Bukë | 1 | Type | Ed Frozen | One variant today. Sandwich Ciabatta (HAT-FB-0035) stays in Ciabatta; it could move here. |
| Grissini | Brumëra & Bukë | 3 | Flavour | Ed Frozen |  |
| Croissant | Brumëra & Bukë | 24 | Line / Filling / Weight | Ed Frozen | 24 variants with 3 attributes is a lot for one picker; the alternative is one family per line (Hotels, Gran Croissant, French, Mini). |
| Cornetto | Brumëra & Bukë | 11 | Line / Filling / Weight | Ed Frozen |  |
| Principini | Brumëra & Bukë | 3 | Filling | Ed Frozen | Mini cornetti (30-35 g); could be a line inside Cornetto. |
| Conchiglia | Brumëra & Bukë | 2 | Filling | Ed Frozen |  |
| Intrecci | Brumëra & Bukë | 2 | Filling | Ed Frozen |  |
| Mini Pain | Brumëra & Bukë | 2 | Filling | Ed Frozen |  |
| Krapfen | Brumëra & Bukë | 6 | Line / Filling / Weight | Ed Frozen |  |
| Muffin | Brumëra & Bukë | 3 | Flavour | Ed Frozen |  |
| Muffin Dough | Brumëra & Bukë | 2 | Flavour | Ed Frozen |  |
| English Muffin | Brumëra & Bukë | 2 | Weight | Ed Frozen |  |
| Savoury Pie (Byrek) | Brumëra & Bukë | 14 | Type / Filling / Weight | Ed Frozen | Kourou filling assumed to be cheese: check. Could split single portions (170-230 g) from trays (1.8-2 kg). |
| Spring Roll | Brumëra & Bukë | 3 | Filling | Ed Frozen |  |
| Pizza | Brumëra & Bukë | 3 | Type / Weight | Ed Frozen |  |
| Mini Savoury Snacks | Brumëra & Bukë | 2 | Type | Ed Frozen | Both 5 kg. |
| Breakfast Classics | Brumëra & Bukë | 5 | Type | Ed Frozen | All described as 'Frozen breakfast pastry' (French Toast as bread). Different products served at the same moment; could stay single. |
| Ice-cream Filled Fruit | Desserts & Ëmbëlsira | 18 | Fruit | Ed Frozen | Cocco Ripieno (HAT-FB-0283) is sold per Box, the others per Kg: fine, the unit is set per listing. |
| Sorbet | Desserts & Ëmbëlsira | 13 | Flavour / Size | Ed Frozen | Granita could stay its own product. Sizes mix kg and litres. |
| Dots | Desserts & Ëmbëlsira | 9 | Flavour | Ed Frozen |  |
| Tartufo | Desserts & Ëmbëlsira | 6 | Flavour | Ed Frozen |  |
| Mochi | Desserts & Ëmbëlsira | 4 | Flavour | Ed Frozen |  |
| Cake | Desserts & Ëmbëlsira | 5 | Flavour / Weight | Ed Frozen | Weight is an attribute, so cakes of other sizes join the same item. |
| Ciambellone | Desserts & Ëmbëlsira | 3 | Flavour | Ed Frozen |  |
| Profiterole | Desserts & Ëmbëlsira | 3 | Flavour | Ed Frozen |  |
| Soufflé | Desserts & Ëmbëlsira | 3 | Flavour | Ed Frozen |  |
| Croccante | Desserts & Ëmbëlsira | 2 | Flavour | Ed Frozen |  |
| Ispirazione | Desserts & Ëmbëlsira | 3 | Flavour | Ed Frozen |  |
| Scacco | Desserts & Ëmbëlsira | 2 | Flavour | Ed Frozen |  |
| Tiramisu | Desserts & Ëmbëlsira | 3 | Type | Ed Frozen |  |
| Tart | Desserts & Ëmbëlsira | 6 | Type | Ed Frozen | Torta di Mele (HAT-FB-0182) is sold per Piece, the others per Box: fine, the unit is set per listing. |
| Precut Cake | Desserts & Ëmbëlsira | 14 | Type / Portions | Ed Frozen | From the descriptions: all are 'Frozen cake, whole cake, pre-cut into 10 or 12 portions'. |
| Single-portion Dessert | Desserts & Ëmbëlsira | 5 | Type / Packaging | Ed Frozen | From the descriptions: 'Frozen single-portion dessert' (the semifreddo is also sold per piece in boxes of 12). Soufflé and Ispirazione have the same description and could join. |
| Ravioli | Ushqime të Thata & Salca | 6 | Type / Filling | Ed Frozen |  |
| Panzerotti | Ushqime të Thata & Salca | 3 | Type / Filling | Ed Frozen |  |
| Bauletti | Ushqime të Thata & Salca | 2 | Filling | Ed Frozen |  |
| Scrigni | Ushqime të Thata & Salca | 2 | Filling | Ed Frozen |  |
| Shaped Filled Pasta (4 kg) | Ushqime të Thata & Salca | 5 | Shape / Filling | Ed Frozen | Shaped, coloured filled pasta; check the Red Hearts filling. |
| Tortellini / Tortelloni | Ushqime të Thata & Salca | 2 | Type / Filling | Ed Frozen |  |
| Gnocchi | Ushqime të Thata & Salca | 2 | Type | Ed Frozen |  |
| Penne | Ushqime të Thata & Salca | 2 | Type | Ed Frozen |  |
| Tagliatelle / Tagliolini | Ushqime të Thata & Salca | 5 | Type | Ed Frozen |  |
| Spaghetti | Ushqime të Thata & Salca | 2 | Type | Ed Frozen |  |
| Strigoli | Ushqime të Thata & Salca | 2 | Size | Ed Frozen |  |
| Rice | Ushqime të Thata & Salca | 1 | Type | Ed Frozen | One variant today; other rice (Arborio, Basmati) joins it. Its description wrongly says fresh pasta. |
| Fresh Pasta | Ushqime të Thata & Salca | 10 | Shape | Ed Frozen | From the descriptions: 'Frozen fresh pasta, price per kg'. Penne, Spaghetti, Tagliatelle and Strigoli have the same description and could join as shapes. |
| Filled Pasta | Ushqime të Thata & Salca | 5 | Shape / Filling | Ed Frozen | From the descriptions: 'Frozen filled pasta, price per kg'. Ravioli, Bauletti, Scrigni, Tortellini and Panzerotti have the same description and could join. |
| Tea Bags | Çajra | 11 | Line / Flavour / Packaging (+ brand) | Bontrade | Brand moved out of the name: another distributor's tea bags (other brand, other pack) join the same product. |
| Matcha Whisk | Acesorë Pijesh | 1 | Material / Prongs | Bontrade | Chasen differ by prong count (about 16 to 120; 80-100 is the usual choice, 70 the classic Kazuho). Ask Bontrade for the count. |
| Matcha | Çajra | 2 | Type / Packaging (+ brand) | Bontrade | Tin per Piece, pouch per Pouch: fine, the unit is set per listing. |
| Room Fragrance | Produkte Higjienike | 23 | Line / Size / Scent | W Center | Macro, Bioclean and Ambient (150 / 450 ml, line name to confirm with W Center) in one item. 11139 and HAT-RM-0001 are the same product (Macro, Oud): merge. Premium scents may cost more; price stays per listing, so that is fine. |
| Insecticide | Produkte Higjienike | 1 | Model / Size / Scent | W Center | One variant today. Its name holds the description: short name and description are split in the CSV. |
| Automatic Dispenser | Produkte Higjienike | 6 | Model / Colour | W Center | Airfresh (air) and Bioclean (toilet) do different jobs; could be two families with Colour only. |
| Urinal Shield | Produkte Higjienike | 4 | Scent | W Center |  |
| Broom Handle | Mjete Pastrimi | 1 | Length / Packaging | W Center | One variant today. |
| Frame Handle | Mjete Pastrimi | 1 | Colour / Length / Packaging | W Center | One variant today (CombiSpeed Pro). |
| Spray Mop | Mjete Pastrimi | 1 | Model / Size | W Center | One variant today. |
| Scrubbing Brush | Mjete Pastrimi | 1 | Model / Length / Packaging | W Center | One variant today. |
| UltraSpeed Pro | Mjete Pastrimi | 4 | Kit | W Center |  |
| Bed Sheet | Dyshekë & Mbrojtës | 4 | Model | Ema Hotelling | Sheets really vary by size too (single, double, king): ask Ema Hotelling. Only Superior Satin has an offer today. |
| Red Wine | Vera & Shampanjë | 4 | Label (+ brand) | Nurellari | Colours from the descriptions: black Debina, red fruits and oak, ruby Montepulciano/Merlot/Cabernet, Bordeaux blend. |
| White Wine | Vera & Shampanjë | 3 | Label (+ brand) | Nurellari | HOLY is a sweet white (Verë e Shenjtë, 100% Pulës). A Style attribute (dry / sweet) could be added. |
| Rosé Wine | Vera & Shampanjë | 1 | Label (+ brand) | Nurellari | Neither red nor white; one variant today. |
| Brandy | Pije me Alkool të Lartë | 1 | Label (+ brand) | Nurellari | ARRABON is a grape brandy with walnut, aged in French oak (description). One variant today; other producers' brandy joins it. |
| Room Door Panel | Pajisje Akomodimi | 1 | Type | Salto | Description says 'several types and models available'. Common types on the market: wired, wireless, touch screen, lock-integrated; finishes black, grey, white. Ask Salto for the models and add Model / Finish before more variants come. |
| Hotel Telephone | Rrjeti & Siguria | 1 | Type / Connection | Salto | Hotel phones on the market vary by type (system, guest-room phone, lobby phone; corded or cordless) and connection (analog, IP, Wi-Fi). |
| Hotel Door Lock | Rrjeti & Siguria | 2 | Model (+ brand) | Salto |  |

## Brand

**Brand is a field of the listing**, not an attribute: every product can have one, so every listing has the field, and hotels can filter and compare by producer. It links to ERPNext's Brand list; a distributor can add a missing producer.

The producer's name is in the product name today, so these products move it to the Brand field:

| Today | Proposed item | Brand | Attributes |
|---|---|---|---|
| Nurellari LAVARDAR Red (+ 3 other reds) | **Red Wine** | Nurellari | Label = LAVARDAR |
| Nurellari LAVARDAR White (+ PULSI Beratit, HOLY) | **White Wine** | Nurellari | Label = LAVARDAR |
| Nurellari SERINA Rosé | **Rosé Wine** | Nurellari | Label = SERINA |
| Nurellari ARRABON | **Brandy** | Nurellari | Label = ARRABON |
| Ronnefeldt Teavelope Earl Grey – 6 × 25 bags (+ 10 flavours) | **Tea Bags** | Ronnefeldt | Line = Teavelope, Flavour = Earl Grey, Packaging = 6 × 25 bags |
| Ronnefeldt Matcha Horai BIO – 30 g tin | **Matcha** | Ronnefeldt | Type = Horai BIO, Packaging = 30 g tin |
| SALTO Luxury Lock | **Hotel Door Lock** | SALTO | Model = Luxury Lock |

The wine colours come from the item descriptions (grape, colour, serving temperature). HOLY is described only as "exclusive sweet wine"; [Decanter](https://www.decanter.com/wine-reviews/albania/berat/nurellari-vere-e-shenjte-berat-albania-2016-65931/) lists it as a sweet white from 100% Pulës. ARRABON's description calls it a grape brandy, so its item is **Brandy**, not Raki.

Rules:

- **Brand is the producer, not the distributor.** Ronnefeldt teas are distributed by Bontrade. The distributor is on the listing, so one Ronnefeldt variant can have listings from several distributors.
- **The brand is part of the variant.** The same attribute values from two brands are two variants, and the automatic title starts with the brand (*Ronnefeldt Tea Bags Teavelope Earl Grey 6 × 25 bags*).

To confirm with the distributor:

- **ZEO** (Brioche ZEO Burger, Burger ZEO Black, Dark / Ethos Sourdough ZEO, Panini ZEO Burger Boy) and **Piccadilly** (4 rolls) look like producer lines of Ed Frozen's supplier. If they are brands, those listings get Brand = ZEO or Piccadilly, and "ZEO" leaves the Type values.
- **W Center product lines** (UltraSpeed, CombiSpeed, SprayPro, Airfresh, Bioclean, Atmos, Buzzter) are lines of a producer that isn't named; ask W Center for it.
- **Katiki Domokos** and **Philadelphia** are ingredient brands inside Ed Frozen pies, not the pie's producer, so they stay in the Filling value.

## Classification from the descriptions

Ed Frozen's item descriptions carry a fixed category ("Frozen cake from EdFrozen. Whole cake, pre-cut into 12 portions."). Using them, 50 products that looked single join a family:

| Description says | Products | Item |
|---|---|---|
| Frozen cake, pre-cut into 10 or 12 portions | 14 (Blanca, Selva Nera, Millefoglie…) | **Precut Cake** (Type, Portions) |
| Frozen single-portion dessert / semifreddo | 5 (Coppa al Pistacchio, Sacher, Zuccotto…) | **Single-portion Dessert** (Type, Packaging) |
| Frozen fresh pasta, price per kg | 10 (Orecchiette, Paccheri, Pici…) | **Fresh Pasta** (Shape) |
| Frozen filled pasta, price per kg | 5 (Girasoli, Panciotti, Ricciole…) | **Filled Pasta** (Shape, Filling) |
| Frozen croissant / hotel croissant | Fagottino Vegano, Girella, Caprice Paris | join **Croissant** |
| Frozen breakfast pastry | Butter Biscuits, Pastel de Nata | join **Breakfast Classics** |
| Frozen bread & rolls | Bagel Poppy Leaven, Focaccia Tradizionale Cotta 650 g, Frisandwich | new items **Bagel** (Type), **Focaccia** (Type, Weight), **Sandwich** (Type), one variant each for now |
| Rice (description wrongly says fresh pasta) | Riso Carnaroli Precotto | new item **Rice** (Type = Carnaroli (precooked)) |
| (W Center) broom handle | Broom handle 140 cm 36x1 pcs | new item **Broom Handle** (Length = 140 cm, Packaging = 36 × 1 pcs) |
| (W Center) spray mop set | SprayPro INOX SET - CombiSpeed 40 cm | new item **Spray Mop** (Model = SprayPro INOX Set, Size = 40 cm) |
| (W Center) deck scrubber | Superior Deck Scrubber 30cm 6x1pcs | new item **Scrubbing Brush** (Model = Superior Deck Scrubber, Length = 30 cm, Packaging = 6 × 1 pcs) |
| (W Center) insect killer | BUZZTER MACRO 243 ml (12x0.243 L) … | new item **Insecticide** (Model = BUZZTER Macro, Size = 243 ml (12 × 0.243 L), Scent = Fruit) |
| (W Center) frame handle | CombiSpeed Pro frame handle blue 10 cm 10x1 | new item **Frame Handle** (Colour = Blue, Length = 10 cm, Packaging = 10 × 1 pcs) |
| (W Center) MSP mop kit | Double Bucket Ready to Go Kit | joins **UltraSpeed Pro** |
| (W Center) scent nebuliser | ATMOS | joins **Automatic Dispenser** |

The descriptions also show that some existing families have the same category and could be merged into one broader item. This is the same choice as decision 1 (how broad an item is):

- Penne, Spaghetti, Tagliatelle / Tagliolini and Strigoli are all *fresh pasta*, so they could become shapes of **Fresh Pasta**.
- Ravioli, Bauletti, Scrigni, Tortellini / Tortelloni and Panzerotti are all *filled pasta*, so they could become shapes of **Filled Pasta**.
- Soufflé and Ispirazione are *single-portion desserts*.

## Products that stay single (2)

- **Mechanical Master Key System (Salto):** designed and priced per hotel (unit *Project*). The levels (grand master, master, room keys) are decided in each project, not chosen from a catalogue, so variants don't help. It stays one product with *Price on Request*.
- **Test001:** test data, to remove.

The last products were classified after checking their descriptions and how the market sells them:

| Product | Item | Variant | Why |
|---|---|---|---|
| DND Room Panel (Do Not Disturb) | **Room Door Panel** | Type = Illuminated: room number, DND, Make Up Room, doorbell | The description says "several types and models available". The market sells wired, wireless, touch-screen and lock-integrated panels in several finishes, so Model and Finish attributes should be added when Salto names its models. |
| Hotel IP Telephone System | **Hotel Telephone** | Type = System: room and front-desk phones with PBX; Connection = IP | Hotel phones vary by type (system, guest-room, lobby; corded or cordless) and connection (analog, IP, Wi-Fi). |
| Bamboo matcha whisk (chasen) | **Matcha Whisk** | Material = Bamboo; Prongs = ? | A chasen is chosen by its prong count (about 16 to 120, usually 80 to 100). Bontrade should give the count. |

Sources: [Honeywell room number plate](https://buildings.honeywell.com/us/en/products/by-category/building-management/lighting/accessories/room-number-plate), [Omnitec DND system](https://www.archiexpo.com/prod/omnitec-systems-s-l/product-60536-2282244.html), [VTech hotel phones](https://hkphones.vtech.com/en/business-phones/hotel-phones), [Hotel Tech Report: hotel phones](https://hoteltechreport.com/news/hotel-phones), [Tezumi: a guide to chasen](https://www.tezumi.com/blogs/tezumi-insights/a-guide-to-chasen), [japanesetea.sg: chasen](https://japanesetea.sg/japanese-tea-pedia/chasen), [Wikipedia: master keying](https://en.wikipedia.org/wiki/Master_keying).

## Data problems to fix before converting

1. **Duplicate products** (`duplicate product` in the CSV):
   - `HAT-FB-0030` and `HAT-FB-0032` are both *Half Baguette 140 g*, both listed by Ed Frozen. The new rule allows one listing per distributor and variant, so one must go, or the two need a value that tells them apart.
   - `11139` and `HAT-RM-0001` are both *OUD MACRO 243 ml*. Only `11139` has a listing, so `HAT-RM-0001` is simply not carried over.
2. **Missing attribute values (23 rows, `?` in the CSV).** The weight, size or colour isn't in the name, for example Lobster Brioche, Piccadilly rolls, most Sorbets, the colour of ATMOS and the prongs of the matcha whisk. Every listing needs a value for every attribute of its item, so the distributor has to supply them.
3. **31 products had no offer.** In the new model a variant is a listing, so these need a distributor.
   - **W Center (28, decided 2026-12-08):** the fragrances, dispensers and urinal shields are W Center's (`new listing, no price yet` in the CSV). The conversion creates their listings unpublished, without a price, for W Center to complete.
   - **Still without a distributor (3, `no offer`):** the Ema Hotelling sheets. Either create unpublished listings for the distributor they came from, or drop them until a distributor lists them.
4. **Product codes are inconsistent.** Ed Frozen products use HAT codes (`HAT-FB-0066`), but W Center and Ema use their own codes or a name (`11139`, `Ema Hotelling 1`). The listing code (LST-…) is now the variant's code, so these codes stay only on today's Items, which are kept for history.
5. **`Test001`** (group Birra, Bontrade) is test data and should not be on the marketplace.
6. **Riso Carnaroli** is rice but described as *Frozen fresh pasta*. Fix the description.
7. **The name holds the description.** W Center product names carry the whole description ("…Aromë dhome PREMIUM Kuti aromash…"). The listing title should be short, with the long text moved to the listing description.
8. **Item groups are in Albanian** (Brumëra & Bukë, Desserts & Ëmbëlsira…). They are existing data and outside this change. Translate them separately if they should be in English too.

Mixed units inside a family (Ice-cream Filled Fruit, Tart, Matcha, Room Fragrance) are no longer a problem: the unit is set per listing.

## Decisions needed (for the functional analysis)

1. **How broad an item is.** Croissant (24 variants, 3 attributes) and Savoury Pie (14) are broad, like the Brioche example. The alternative is one item per line (Croissant Hotels, Gran Croissant…), which gives shorter pickers but more cards.
2. **Who owns items and attributes.** Can a distributor create a new item and new attribute values, or does Hatix approve them, as it verifies distributors today? This decides how much of the portal is distributor self-service (version C) and how duplicates are prevented.
3. **Picture per variant or per item.** Ed Frozen has a picture per flavour today. The listing already has its own picture, so keep it where it exists and fall back to the item's.
4. **Price display on the card.** Show "from <lowest listing price>" on the item card, and the exact price after the hotel picks a variant.
5. **Search and filters.** Search should find an item by a variant's words ("Earl Grey" finds Tea Bags), so the listing title and the attribute values need to be searchable. The attributes can become marketplace filters (Flavour, Weight…).
6. **Existing orders and quotes.** They point to today's Items and listings. Today's Items stay (disabled for new listings) so history keeps working; the listings move to the family item.

## What changes in the app (outline, for the specification)

- **HAT Listing:** add the *HAT Listing Attribute* table; the listing's code and title are the variant's code and name. Make `uom` editable with `fetch_if_empty`. Validate the attribute values against the item, and replace `validate_one_offer_per_product` with one listing per distributor and variant.
- **Item:** no change; it stays a plain product. Variants are on the listings.
- **Marketplace (`get_marketplace`):** one card per item, with the lowest price and the number of variants.
- **Product page (`get_product`):** load the item, its attributes, and the listings grouped by attribute values, with a picker and the offers for the chosen variant.
- **Cart and order request:** lines already take the unit from the listing (`hat_listing.py`, `cart.py`). Add the attribute values to the lines (the title is already the line description).
- **Quote request:** a quote request asks every distributor for an item, without a listing, and takes the unit from the Item (`add_to_quote_request` in `hat_quote_request.py`). For an item with variants, the line also needs the attribute values the hotel picked, and a unit the hotel can change.
- **Distributor portal (version C):** pick an item, fill the attribute values and unit, then the price, or propose a new item.
- **Conversion script:** read `variant-families.csv`, create the family items, then update each listing: set `item` to the family item, fill `title`, `uom` and the attribute values. Disable today's variant Items for new listings. Dry run first, like `sync_from_dev.py`.
