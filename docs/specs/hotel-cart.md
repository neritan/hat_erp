# Hotel Cart — Review and Check Out Marketplace Orders

Status: **built** (2026-10-23) on branch `feat/hotel-cart` — awaiting HAT review. Builds on
[marketplace.md](marketplace.md).

## Goal
Until now *Add to Order* silently put each product into a Draft order per distributor, and the
hotel had to find and send each draft by hand. The button is now **Add to Cart** everywhere
(marketplace offers, listing form and list), including offers priced on request. The cart gives the hotel one place to review
everything it has picked on the marketplace — grouped by distributor, with quantities, prices and
totals — and to place all its orders in one go (**Place Order**; there is no payment step yet).

## Decisions (HAT, 2026-10-23)
| Topic | Decision |
|---|---|
| Owner | **Shared per hotel**: every user of the hotel sees and fills the same cart |
| Distributor minimum order | **Warn only**: below *Minimum Order* the hotel is warned but can still send |
| Place Order | **All distributors at once**, with *Order only this* per distributor |

## How it works
- The cart is the hotel's **Draft HAT Order Requests** (one per distributor), so nothing new is
  stored and the order workflow, partner prices and commission are unchanged.
- **Cart page** (`/desk/hat-cart`, sidebar *Cart*, *Cart (n)* button on the Marketplace): one card
  per distributor with its lines (product, unit price, quantity, amount), subtotal and minimum
  order status; quantities can be changed and lines removed (a distributor with no lines left
  disappears from the cart). HAT staff pick the hotel.
- **Place Order** asks once for *Delivery needed by*, *Delivery address* (the hotel's addresses) and
  notes, then runs *Send to Distributor* on every draft. Each distributor's part succeeds or fails
  on its own (e.g. a listing below its minimum quantity) and the result lists both.
- Below a distributor's *Minimum Order*: orange warning on the cart card and when placing the order, and an
  alert when the order is sent from its own form.
- **Cart badge** (`improve_marketplace`, 2026-12-02): while the hotel's cart has lines, the sidebar
  *Cart* shows their number in a badge (a dot when the sidebar is collapsed). It updates when a line
  is added, changed, removed or ordered, and when the user moves to another page. No badge for an
  empty cart, or for HAT staff (they have no cart of their own).
- **Unused carts** (`improve_marketplace`, 2026-12-02): a hotel's cart is emptied when nobody at
  the hotel has changed it (added, changed or removed a line) for **14 days**, set in HAT Settings →
  Cart (0 = never). It counts from the cart's last change, not each line's age, so a cart being
  built over several days keeps all its lines. A daily job deletes the hotel's Draft order requests
  (Deleted Documents keeps a copy); distributors never saw them. Drafts linked to a quote request
  are left alone. The cart page says when the cart will be emptied. Prices are worked out again
  when the order is sent, so a two-week-old cart is still sent at today's prices.

## Rules
- Line quantity must still meet the listing's minimum quantity (existing rule).
- Out-of-stock or unpublished listings are flagged on the cart line (existing warning on send).
- Only drafts are in the cart; sent orders follow the normal workflow.

## Acceptance criteria
- [x] Two users of the same hotel see the same cart; another hotel's user does not
- [x] Cart groups lines by distributor with subtotals and grand total; count matches lines
- [x] Changing quantity updates amount and totals; quantity 0 / remove deletes the line; last line removes the draft
- [x] Below minimum order → warning, the order is still sent
- [x] Place Order sends every draft (status Sent) with delivery date, address and notes; *Order only this* sends one
- [x] A failing distributor part (below listing minimum qty) is reported; the others are still sent
- [x] Automated: `hat/tests/test_cart.py` (13 tests — shared cart, cross-hotel access, totals/count,
  quantity and removal, minimum quantity and minimum order, partial failure, unexpected and database
  errors, single-distributor order, empty cart, unavailable lines, constant query count)
- [ ] Checked in the browser as a Hotel user
- [x] A cart nobody changed for the set days is emptied; one recent change keeps the whole cart;
  0 keeps carts; drafts from quote requests are kept (`test_unused_carts_are_emptied`)
- [ ] The cart page shows the day the cart will be emptied
- [ ] The sidebar *Cart* shows the number of lines while the cart has any, right after adding to the
  cart, and disappears when the cart is emptied or ordered

## Out of scope
Saved carts / templates for repeat orders, scheduled (recurring) orders, payment / checkout.
