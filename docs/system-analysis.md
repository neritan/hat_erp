# Hatix system analysis and next steps

Date: 2026-12-02 · Based on `dev` at 4ee0435 (PR #18)

## What Hatix covers today

The full flow from finding a supplier to placing an order:

- directory of hotels and distributors, partnerships and ratings;
- marketplace with listings (variants, prices, price on quantity, facts, documents, certifications, insights);
- hotel cart and order requests;
- quote requests with sealed quotes;
- in-app notifications;
- reports;
- the public website with join requests and contact form;
- Hatix-only navigation for hotels and distributors;
- the desk theme, set in HAT Settings.

The gaps are mostly in what happens after an order is placed, and in a few operational basics.

## Fix first

| # | Problem | What to do |
|---|---|---|
| 1 | **New users may not get their password email.** The local error log has 66 "Unable to send new password notification" errors and a failed login-link email, because outgoing email isn't set up there. Not yet checked on dev. Without email, a user created from an approved join request never gets a login. | Check that dev has an outgoing email account before real hotels sign up. This is covered by the Google Workspace integration (see business gap 2). |
| 2 | **"L NaN" on Sales This Month** (Hatix home). The card sums `total_amount` of this month's orders in ALL; when no orders match, it shows NaN. | Make the card show 0 when there are no orders. |
| 3 | **Dev is deployed without running the tests.** `deploy-dev.yml` builds, deploys and only pings `/api/method/ping`. | Add a job that runs `bench run-tests --app hat` before the deploy, so a broken `dev` doesn't reach the server. |
| 4 | **There are no automatic backups.** `deploy/dev/README.md` only has a manual `bench backup` command. | Set up a nightly backup with files, copied off the server, before real data arrives. |
| 5 | **The error log is mostly test noise.** About 465 of the 541 local errors in a week come from test runs (missing `_Test` files, the 366-day report check). | Make the tests clean up after themselves, or not write to the Error Log. |
| 6 | **The spec statuses in `docs/specs/README.md` are out of date.** Every feature still says "awaiting HAT review", and Price on Quantity and the desk theme still say "building", although both are merged. | Update the statuses. |

## Business gaps

| # | Gap | Proposal | Decision |
|---|---|---|---|
| 1 | **Hatix can't bill its commission yet.** Each order works out its commission from the partnership, but nothing turns that into an invoice. | A monthly commission statement per distributor, created as an ERPNext Sales Invoice to that distributor. | **Version 2.** |
| 2 | **Notifications only reach people who are logged in.** They are in-app only, and the app never sends email. Hotels and distributors who aren't logged in miss new orders, quote requests and awards. | Email for these events; WhatsApp later. | **In progress:** Google Workspace integration (also fixes the password emails, "Fix first" 1). |
| 3 | **The app is English only.** The website is Albanian first, but the HAT app has no translations, so hotel and distributor staff see English labels. | Albanian translations for HAT's own labels. | **Planned for next week.** |
| 4 | **Repeat ordering.** Hotels reorder the same supplies every week. | An "Order again" button on a past order, and saved product lists. | **Good idea; how to do it is still being decided.** |
| 5 | **No ERPNext documents are created.** Orders stay as HAT Order Requests; there are 0 Sales Orders. Distributors and HAT can't follow stock, delivery or accounting in ERPNext. | Optionally create Sales Orders or Delivery Notes from accepted orders. | **Agreed; to be integrated in a later version.** |

## Smaller ideas

- **Hatix staff dashboard:** order value, commission earned, active hotels and distributors, and listings with low completeness.
- **Onboarding checklist:** after a join request is approved, guide the new user through their profile, coverage area and first listing.
- **Hotels confirm delivery:** the hotel marks an order as delivered, which then allows the rating.

## Suggested order

1. Email (Google Workspace) and the Sales This Month fix.
2. Albanian translations.
3. Tests in CI, and automatic backups.
4. Repeat ordering, once designed.
5. Version 2: commission statements, then ERPNext documents.

## Ideas from the team (2026-12-02)

Proposals only; nothing is decided or built yet.

| # | Idea | Proposal | Fit and size |
|---|---|---|---|
| 1 | **Recurring orders** (weekly or monthly, approved before sending) | A standing order on the hotel: listings with quantities, how often, the next date. A daily job creates the draft order request and notifies the hotel. Nothing reaches the distributor until someone at the hotel approves it. | Good fit. It is "Order again" plus a schedule, so it comes after Order again and saved lists. The reminder needs email (Google Workspace). Medium. |
| 2 | **Spending limits per user** | A limit on each hotel user, per order or per month. An order over the limit goes to a new "Awaiting approval" workflow step before "Send to Distributor", approved by a hotel approver role. | Good fit; order requests already go through a workflow. Medium. |
| 3 | **Several properties, one login** | One user linked to several hotels, with a "current hotel" switch. The cart, orders and marketplace follow the chosen hotel. | A hotel user belongs to one hotel today, so this touches permissions everywhere. Medium to large. Design it with 2 as one "hotel groups" project. |
| 4 | **Sample requests** before a bulk order | A "samples available" option on the listing. The hotel sends a sample request (small quantity, free or a set price, no commission), the distributor accepts or declines it, with a limit per hotel per listing. | Good fit; helps new partnerships start. Small to medium. |
| 5 | **Partial deliveries and complaints** | The distributor marks a line as short or out of stock. For each line the hotel chooses to wait for the rest, take a substitute (another variant or listing) or drop the line. The hotel confirms delivered quantities. A complaint on an order line has a reason, a photo, the outcome wanted (replacement or credit) and a status; it can affect the rating. | The most important of these. Hatix stops at "order sent" and has no delivery step. Commission should be on what was delivered, so this comes before commission billing (v2). Large. |
| 6 | **Live stock, "only 3 left"** | An availability status the distributor sets on each listing: In stock / Low / Out of stock / Back on (date), with "last updated" shown. An optional quantity shows "Only N left" below a threshold. | Exact live stock needs a link to each distributor's stock system, and a wrong number causes the problems in 5. Start with the status. Small. |
| 7 | **Sponsored placements** (e.g. +2% commission for a top spot) | A "Sponsored" boost: at most 1–2 places per category or search, always labelled **Sponsored**, and only for listings that still match the hotel's filters (allergens, region, available). | Good revenue source: a higher commission per order means the distributor pays only when they sell. The label keeps hotels' trust in the ranking. Collecting the extra needs commission billing, so it belongs with v2. Small to medium. |

Proposed order:

1. After quote requests with several variants: 5, then 4 and 6 (quick wins).
2. After Order again: 1.
3. As one "hotel groups" project: 2 and 3.
4. With commission billing in v2: 7.
