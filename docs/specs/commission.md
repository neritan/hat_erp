# Hatix Commission Model (HAT-126)

## Goal
Hatix earns a commission on every marketplace order, paid by the distributor. One flat rate
would block low-margin basic goods and push prices up, so the rate follows the **product
category**. Hatix sets a rate per category, may agree a different rate with each distributor, and
lowers the rate for large orders. Source: HAT's deck *"Struktura e Komisioneve për Distributorët"*
(`docs/hatix-commission-brief.md`) and the decisions taken with HAT on 2026-12-11.

## Actors & permissions
| Actor | Can see | Can do |
|---|---|---|
| HAT staff | everything | set category rates, order-amount reductions and the default rate in Hatix Settings; set each distributor's agreed rates and reductions |
| Distributor | the commission of each of its own orders (rate and amount per line, order total); its own agreed rates and reductions (read-only) | nothing: it cannot change rates |
| Hotel | nothing about commission | — |

Hotels never see a commission rate, reduction or amount: not in forms, lists, cart, reports,
dashboard cards or the API (unchanged rule).

## User stories
- As HAT staff, I want to give each product category its own commission rate, so that basic food
  carries a low rate and services a high one.
- As HAT staff, I want to record the rate agreed with a distributor for a category, so that the
  agreement is applied to its orders automatically.
- As HAT staff, I want large orders to get a lower rate, so that distributors are rewarded for
  volume.
- As a distributor, I want to see the commission on each of my orders and the rates agreed with
  Hatix, so that I know what I will pay.

## Data model
- New child DocType **HAT Category Commission** (used by both tables below):
  | Field | Type | Notes |
  |---|---|---|
  | `item_group` | Link Item Group, required | a category or product group of the product tree |
  | `commission_rate` | Percent, required | 0–100 |
- New child DocType **HAT Commission Reduction**:
  | Field | Type | Notes |
  |---|---|---|
  | `from_amount` | Currency (ALL), required | order total (without VAT) from which the row applies |
  | `coefficient` | Float (3 decimals), required | 0 ≤ coefficient < 1; the rate is multiplied by (1 − coefficient) |
- **HAT Settings**, new tab **Commission** (HAT staff only):
  - `default_commission_rate` (existing field, moved to this tab): used when no category rate applies.
  - `category_commissions`: Table HAT Category Commission. One row per category; no category twice.
  - `commission_reductions`: Table HAT Commission Reduction. No amount twice; rows sorted by
    amount on save.
- **Supplier** (distributor form), new tab **Commission** (custom fields, `hat_` prefix, shown for
  distributors only):
  - `hat_commission_rates`: Table HAT Category Commission, the rates agreed with the
    distributor; no category twice.
  - `hat_commission_reductions`: Table HAT Commission Reduction, the reductions by order amount
    agreed with the distributor; same checks and sorting as in Hatix Settings.
  Permission level 1: HAT staff read and write; distributors read only (they get read at level 1,
  so they also see *Verified by Hatix*, read-only); hotels see nothing.
- **HAT Order Request Item**, new fields, permission level 1 (HAT staff and the distributor read,
  hotels nothing), all read-only:
  | Field | Type | Notes |
  |---|---|---|
  | `commission_base_rate` | Percent | rate before the reduction |
  | `commission_source` | Data | *Distributor rate*, *Category rate* or *Default rate* |
  | `commission_rate` | Percent | rate applied: base rate × (1 − coefficient) |
  | `commission_amount` | Currency | line amount × rate applied |
- **HAT Order Request**, permission level 1 (as today): `commission_type`, `commission_amount`,
  plus new `commission_coefficient` (Float, read-only), the reduction applied to the order.

## Rules
1. **Distributor pays.** Commission is computed on the **amounts without VAT**: listing prices are
   entered without VAT, so the line amount is the base.
2. **Base rate of a line**, from the line's product group (`item_group`), the first match wins:
   1. the distributor's agreed rate for that group, or for the nearest parent category in its
      *Commission* tab;
   2. otherwise the Hatix Settings rate for that group, or for the nearest parent category;
   3. otherwise the Hatix Settings default rate.

   The distributor's table is searched up the whole tree before Hatix Settings, so an agreement
   on "Ushqim & Pije" wins over a Hatix rate on "Kafe".
3. **Reduction for the order amount**: if the distributor has its own reduction rows, they are
   used **instead of** Hatix Settings' rows; otherwise Hatix Settings' rows are used. The row with
   the highest *from amount* not above the order total gives the coefficient; no row, or a total below the first row, gives 0. The same
   coefficient applies to every line of the order, including agreed distributor rates.
   Rate applied = base rate × (1 − coefficient). Example: 8% with coefficient 0.09 →
   8 − 0.72 = 7.28%.
4. **Line commission** = line amount × rate applied / 100, rounded to the currency precision.
   **Order commission** = sum of the line commissions.
5. **When the rates are fixed.** While the order is a Draft, the commission is an estimate,
   recalculated on every save. It is fixed when the prices are final: when an **Order** is sent
   (Draft → Sent), and when a **Request for Quotation** is quoted (→ Quoted). From then on, a
   change in Hatix Settings or in the distributor's rates does not change the order. If HAT staff
   later correct a line's quantity or price, that line's commission is recalculated with the rate
   already fixed.
6. **Partnership unchanged (to be decided later).** If the order has an Active partnership, its
   commission terms apply exactly as today (percentage of the total, fixed amount per order, or
   none), at order level, and the line commission fields stay empty.
7. **Nothing configured = today.** With no category rates, no distributor rates and no
   reductions, every line gets the default rate and the order commission equals today's
   (total × default rate).
8. `commission_type` shows where the commission comes from: the partnership's type, or
   *HAT Default* when Hatix rates apply (as today).
9. Reports and dashboard cards keep using the order's `commission_amount`, so *Sales by
   Distributor* and *Commission Earned* include the new commission without change.

## Acceptance criteria
- [x] Hatix Settings has a *Commission* tab with the default rate, the category rates and the
      order-amount reductions; a category twice, a rate outside 0–100 or a coefficient outside
      0–1 is refused.
- [x] The distributor form has a *Commission* tab with agreed rates and agreed reductions: HAT
      staff can edit it, the distributor sees it read-only, a hotel does not see it.
- [x] Category rate "Ushqim & Pije" 5%: a 10,000 ALL coffee line gives 500 (inherited from the
      parent category).
- [x] Category rates food 5% and equipment 12%: an order with a 10,000 ALL line of each gives
      1,700.
- [x] A distributor's agreed rate of 4% on "Ushqim & Pije" wins over the Hatix rate of 6% on
      "Kafe": a 10,000 ALL coffee line gives 400.
- [x] Reduction "from 100,000 ALL: 0.09" and an 8% category: a 120,000 ALL order gets 7.28%
      (8,736 ALL); a 90,000 ALL order keeps 8% (7,200 ALL).
- [x] The reduction also applies to a distributor's agreed rate.
- [x] A distributor with its own reductions "from 80,000: 0.25" and "from 200,000: 0.4" gets 0.25
      on a 100,000 ALL order and none on 60,000 ALL, even if Hatix Settings has "from 50,000: 0.1";
      a distributor without its own rows gets Hatix Settings' 0.1.
- [x] Rates fixed at sending: after an Order is sent, changing the category rate leaves its
      commission unchanged. A Request for Quotation is fixed when it is quoted.
- [x] An Active partnership with 5% commission still wins (5% on 9,000 = 450): the existing test
      passes.
- [x] With nothing configured and a 3% default rate, a 10,000 ALL order gives 300, as today.
- [x] A distributor sees the commission rate and amount per line and the order total on its own
      orders; it cannot see another distributor's orders or rates.
- [x] A hotel user sees no commission field, rate or amount in the order form, cart, reports,
      dashboard cards or API.
- [ ] Works on Frappe 16 (dev server) and Frappe 17 (local). *(Frappe 17 checked; Frappe 16 after deploy.)*

## Out of scope (this version)
Volume tiers on monthly turnover, paid add-ons (+2 / +3 / +4: top position, promotion, exclusive
badge), the yearly certification fee, the preferential-price clause, a monthly commission
statement, invoicing and fiscalization, EUR. The partnership's commission terms stay as they are
until HAT decides how they combine with the category rates.

## Open questions
1. **Partnership and category rates:** should a partnership's commission keep winning, be
   removed, or combine with the category rates? *(HAT: decide later; today the partnership wins.)*
2. **Starting rates:** which rate for each top-level category? *Rec: from the deck's bands —
   food & drinks 3–6%, fresh products 5–8%, textiles & consumables 8–12%, equipment &
   furniture 10–15%, services & artists 12–20%; premium products and software to be decided.*
   *Construction & renovation (HAT-132, 2026-12-15): 4–8%, category rate 6%.*
3. **Reduction rows:** which amounts and coefficients to start with? *(Set by HAT staff in
   Hatix Settings; none by default.)*
