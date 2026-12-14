# Brief for Claude Code — Hatix Commission Model

> Hand this whole file to Claude Code in the `hat` repo.
> Source: HAT's deck *"Struktura e Komisioneve për Distributorët"* (received 2026-12-11) plus earlier
> analysis. Rates below come from HAT's deck. Points marked ⚠ are proposals, not HAT decisions.

## What to do

1. **Spec first.** Use the `hat-functional-analyst` agent to write `docs/specs/commission.md`
   in the standard spec format, based on this brief and the code as it is today
   (HAT Settings, HAT Partnership, HAT Order Request, Sales by Distributor report, `hat/tests/`).
   Add the feature and the decisions below to `docs/specs/README.md`.
2. **Then build** with the `hat-developer` agent. Everything in this brief must be **configurable by HAT staff**
   (rates, bands, tiers, thresholds, add-ons, category mapping), never hard-coded, because several
   points are still open. Where a default is needed, use the ⚠ proposal and list it under Open questions.
3. Add automated tests for every acceptance criterion. All existing tests must still pass,
   especially the existing partnership-commission tests.
4. Must work on Frappe 16 (dev server) and Frappe 17 (local).

## Decisions from HAT (the deck)

### 1. No flat rate: the commission depends on the category, between 3% and 20%
A flat rate (for example 10%) would block low-margin basic goods, push prices up and remove the
"preferential price" promise. HAT's commission follows the distributor's margin in each category:

| Commission group (deck) | Typical distributor margin | HAT commission band | Goal |
|---|---|---|---|
| Ushqime bazë & Pije (basic food & drinks) | 10–18% | **3–6%** | High daily order volume |
| Produkte të freskëta (fresh products) | 15–22% | **5–8%** | Frequent deliveries |
| Tekstile & Konsumatorë (textiles & consumables) | 25–40% | **8–12%** | HoReCa preferential prices |
| Pajisje & Mobilim (equipment & furniture) | 30–45% | **10–15%** | High-value invoices |
| Shërbime & Artistë (services & artists) | 40–70% | **12–20%** | Maximum service margin |

### 2. Rule 01: lower rate with higher monthly volume
| Tier | Monthly turnover (deck, in EUR) | Commission |
|---|---|---|
| Niveli 1 · Bazë | up to €5,000 | 8% |
| Niveli 2 · Rritje | €5,000 – €15,000 | 7% |
| Niveli 3 · Partner Top | above €15,000 | 6% |

### 3. Rule 02: annual "Verifikuar nga HATix" certification fee
Distributors pay a yearly fee to be *Verified by HATix*. It covers audit costs and filters out
unserious suppliers. Ties to the existing `Supplier.hat_verified` (only verified distributors publish).

### 4. Rule 03: preferential price clause
Prices on Hatix must be at least **3–5% lower** than the distributor's standard prices outside the platform.

### 5. Paid growth incentives (extra commission points)
| Add-on | Extra commission | What the distributor gets |
|---|---|---|
| Pozicionim Top në Kërkim | **+2%** | Shown first at the top of its category |
| Fushata Direkt te Blerësit | **+3%** | Monthly promotion to the HAT hotel network |
| Stema "Partner Ekskluziv" | **+4%** | Badge + priority access to large HoReCa tenders |

### Already decided earlier (keep)
- Every registered party is a HAT partner, so every order carries commission.
- The **distributor pays** the commission ⚠ (implied by the deck's title, "for distributors"; confirm).
- Commission is HAT ↔ distributor business: **hotels never see it** (no rates, tiers, add-ons, amounts).
- Prices in ALL only.
- An Active HAT Partnership with its own commission terms already overrides the default (built and tested).

## Proposed design ⚠ (for the spec; confirm with HAT)

### Mapping deck groups to the product tree
Commission is set on **Item Group**, inherited down the tree (the nearest group with a rule wins),
so the mapping is data HAT staff can change. Proposed starting mapping:

| Commission group | Product tree groups |
|---|---|
| Ushqime bazë & Pije | 1.1, 1.2, 1.4 *Ushqime të Thata & Salca*, 1.4 *Desserts & Ëmbëlsira* |
| Produkte të freskëta | 1.3, 1.4 *Bulmet & Vezë*, 1.5 |
| Tekstile & Konsumatorë | 3.1, 3.2, 3.4, 3.5 |
| Pajisje & Mobilim | 2.1–2.4, 3.3, 4.1 |
| Shërbime & Artistë | 5.1–5.7 |
| **Not covered by the deck** | 1.6 Premium products, 4.2 Software → open question |

### Data model
- **`HAT Commission Group`** (new): name (e.g. "Ushqime bazë & Pije"), `min_rate`, `max_rate`,
  `default_rate` (Percent), child table of Item Groups.
  Validation: min ≤ default ≤ max, and each Item Group belongs to only one group.
- **Distributor rate per group** (new child table on `Supplier`, HAT staff only): commission group,
  agreed rate. It must be inside the group's band. This is where HAT records the rate it negotiated with each distributor.
- **Volume tiers** (child table in `HAT Settings`): from amount → to amount (in **ALL**), tier name,
  rate adjustment in percentage points (⚠ defaults 0 / −1 / −2, which turns 8 → 7 → 6).
- **Add-on programs** (`HAT Commission Add-on`, new): name, extra points (+2 / +3 / +4), effect
  (top search position / promotion / exclusive badge). Distributor subscriptions are stored as rows on
  `Supplier`: add-on, from date, to date.
- **Certification** fields on `Supplier`: certification fee, paid on, valid until.
- **Preferential price**: a "preferential price clause accepted" check + date on `Supplier`.
  It cannot be enforced automatically; see the open questions.
- **On `HAT Order Request Item`**: snapshot fields `commission_rate`, `commission_amount` and
  `commission_source` (Partnership / Distributor rate / Group default / HAT Default), all hidden from hotels.
  The request total commission is the sum of its lines.

### How the rate for one order line is worked out ⚠
1. An Active partnership with commission terms → use it, as today (no tier adjustment).
2. Otherwise, the distributor's agreed rate for the line's commission group.
3. Otherwise, the commission group's default rate.
4. Otherwise, the `HAT Settings` default rate (today's behaviour).
5. Apply the **volume tier** adjustment (steps 2–4 only), never below the group's `min_rate`.
6. Add the **add-on** points of the add-ons active on the order date (steps 1–4 ⚠).

- **Commission per line**, because each line has its own category.
- **Rate fixed when the order is sent**; the amount is recalculated on the delivered or confirmed amount at *Completed*.
- **The volume tier** comes from the distributor's **Completed** order value in the **previous
  calendar month** ⚠. This keeps the rate stable within a month and avoids retroactive changes.

### Effects of the add-ons
- **Top search position**: these distributors' listings sort first in their category in the Marketplace and on the Product page.
- **Promotion**: a flag and dates only, for HAT staff's campaign work (no automation).
- **Exclusive Partner**: a badge visible to hotels on listings and the distributor profile, and
  priority in Quote Requests ⚠ (for example, notified first). The exact meaning is an open question.

### Privacy (check everywhere: forms, lists, pages, reports, dashboard cards, API)
- **Hotels**: see no commission, band, tier or add-on point. They see only the effects: badges and ordering.
- **Distributors**: see their own rates, tier, add-ons and commission amounts. They never see other distributors'.
- **HAT staff**: see everything.

### Reports
- Extend **Sales by Distributor** with commission per group, tier and add-on.
- Add a **monthly Commission Statement** per distributor: lines, rates, amounts, total.
  It is HAT staff only, and each distributor sees its own statement.

## Acceptance criteria (examples use the ⚠ defaults)
- [ ] A food line (group 3–6%, distributor rate 5%) for 10,000 ALL gives 500 commission.
- [ ] One order with a food line (5%) and an equipment line (12%) of 10,000 ALL each gives 1,700.
- [ ] A distributor rate outside its group band (for example 2% for food) is blocked.
- [ ] A distributor in tier 2 last month gets −1 point; the rate never falls below the group minimum.
- [ ] An Active partnership with 5% commission still wins (5% on 9,000 = 450): the existing test passes.
- [ ] An active "Top Search" add-on adds +2 points, and its listings sort first in their category.
- [ ] An expired add-on adds nothing.
- [ ] The rate is fixed at send. Changing the group rate afterwards does not change orders already sent.
- [ ] A hotel user sees no commission field, rate or amount in forms, cart, reports, dashboard or API.
- [ ] A distributor sees only its own commission data and statement.
- [ ] With no groups configured, behaviour equals today (HAT Settings default).

## Open questions for HAT (list them in the spec with a recommendation)
1. **Rate within the band:** is it negotiated per distributor, or one rate per group? *Rec: per distributor, inside the band.*
2. **Volume tiers vs bands:** the deck's tiers (8/7/6%) are fixed numbers, but the bands run from 3% to 20%.
   Do tiers replace the category rate, or reduce it? *Rec: reduce it by points, with a floor at the group minimum.*
3. **Tier thresholds are in EUR, but Hatix is ALL only:** which ALL amounts should HAT staff set?
   And which period counts: last month, the current month, or a rolling 30 days?
4. **Unmapped categories:** what band applies to 1.6 Premium products and 4.2 Software?
5. **Add-ons vs partnership:** do add-on points apply on top of partnership commission? Can the total exceed the group maximum?
6. **"Priority access to tenders":** what does it mean in Quote Requests? Earlier notice, notified first, or a reserved share?
7. **Certification fee:** how much, and paid how? When it expires, is the distributor unverified automatically, or only flagged?
8. **Preferential price clause:** how will HAT check it? Options: a signed declaration only, the distributor declares its
   off-platform price per listing, or spot checks by HAT. *Rec: declaration + spot checks.*
9. **Who pays:** the distributor only? *Rec: yes, as the deck implies.*
10. **Invoicing:** monthly statement → invoice? Should HAT's commission invoice be created in ERPNext (with
    Albanian fiscalization)? *Rec: statement now, invoicing in a later feature.*

## Out of scope (this version)
Commission invoicing and fiscalization, payments, automatic enforcement of the preferential-price
clause, campaign automation, EUR.
