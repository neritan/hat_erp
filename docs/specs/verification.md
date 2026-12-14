# Verified by HATix: application, review and yearly renewal

Status: built on `HAT-131-Verified-by-HAT-application-review-and-yearly-renewal`, awaiting HAT review · decisions of 2026-12-14 included (see the end) · Idea: Gladiola · Background: [hatix-commission-brief.md](../hatix-commission-brief.md) (Rule 02, yearly fee)

## Goal

Today HAT staff tick *Verified by Hatix* on a distributor by hand, with no record of what they checked and no end date. Distributors should instead **apply** from their own dashboard and upload their documents. HAT staff then **review** the application against a checklist and **approve** or **reject** it, giving a reason. The badge **expires after a year** unless the distributor renews it.

The tick keeps the meaning it has today. Only a verified distributor can publish listings, hotels only see and search verified distributors, and the badge shows on the distributor profile and on product cards. None of that changes.

## What stays manual

The app records these checks; people do them.

| Check | Who | What the app keeps |
|---|---|---|
| NIPT is active in the business register (QKB) | HAT staff, on the public register | Ticked, by whom, when |
| The documents prove the right to distribute | HAT staff | Ticked, by whom, when |
| Visit to the warehouse or distribution point | HAT staff, on site | Done, date, by whom, notes |
| Yearly fee paid (bank transfer) | HAT staff | Paid, date, payment reference |
| Conditions for keeping the badge (few complaints, deliveries on time) | HAT staff, at renewal | Their decision, in the review |

## Application (HATix Verification Request)

This is a new DocType. A distributor has **at most one open request** at a time: Draft, Pending Review or Rejected.

| Field | Rule |
|---|---|
| Distributor | Their own Supplier, set automatically for distributor users |
| Type | New or Renewal; Renewal when the distributor is already verified or was before |
| Status | Draft → Pending Review → Approved / Rejected; later Expired or Revoked |
| Documents | Table, one row per file (see below) |
| Rejection Reason | Required to reject; shown to the distributor |
| Checklist | Staff-only fields (see Review) |
| Verified Until | Set on approval |

**Documents** (child table HAT Verification Document):

| Field | Rule |
|---|---|
| Document Type | Business register extract (QKB) · Contract with the manufacturer or brand · Wholesale purchase invoice · Certificate of origin · Other |
| File | Required; PDF or JPG only; at most 10 MB; private |
| Note | Optional |

**Submit** ("Send for review") needs no documents. The distributor sends what they have, and HAT staff judge whether it is enough when they review: they tick *Documents accepted*, or reject the request and say what is missing.

Submitting moves the request to **Pending Review** and notifies HAT staff.

The files are **private**. Only the distributor's own users and HAT staff can open them, never hotels or other distributors.

## The distributor's dashboard

- An **"Apply for Verified by HATix"** button for a distributor who isn't verified and has no open request. It opens a new request.
- When a request exists, its **status** shows instead. A rejected request also shows the **rejection reason** and an **Edit and resend** button.
- For a verified distributor, the dashboard shows **"Verified by HATix until <date>"**. From 30 days before that date it also shows a **Renew** button, which opens a Renewal request. That request starts with the previous request's documents, and the distributor replaces any that have changed.

## Review (HAT staff)

HAT staff work from the list of requests in Pending Review. The request form has a **checklist** that only HAT staff can edit (a permission level of its own):

1. NIPT active in the business register: tick, by, on
2. Documents accepted: tick, by, on
3. Site visit done: tick, date, by, notes
4. Yearly fee paid: tick, date, payment reference

For a renewal, the form also shows the distributor's rating figures from the last 12 months: average rating, delivery rating and number of ratings. This helps staff judge whether the distributor still meets the conditions.

**Actions:**
- **Approve** works only when all four checks are ticked. It:
  - sets the request to Approved
  - ticks `hat_verified` on the Supplier
  - sets `hat_verified_until`:
    - one year from approval
    - for a renewal approved before the old date ran out, one year from the old date, so the distributor loses no days
  - notifies the distributor
- **Reject** needs a rejection reason. The request goes to Rejected and the distributor is notified. The distributor can edit it and send it again, which puts it back in Pending Review.
- **Revoke**, on an approved request, needs a reason. It:
  - sets the request to Revoked
  - unticks `hat_verified`
  - notifies the distributor

`hat_verified` can no longer be ticked on the Supplier by hand. Only an approved request ticks it. Unticking by hand stays possible for emergencies, but Revoke is the normal way.

## Supplier fields

| Field | Rule |
|---|---|
| `hat_verified` | As today. Set by Approve, cleared by Revoke or expiry |
| `hat_verified_until` (new) | Date; HAT staff only; shown read-only to the distributor |
| `hat_verification_request` (new) | Link to the request that gave the current badge; read-only |

## Expiry

A daily job does the following:
- **30 days** and **7 days** before `hat_verified_until`, it reminds the distributor to renew.
- After `hat_verified_until` **plus the grace period**, it:
  - unticks `hat_verified`
  - sets the request to Expired
  - notifies the distributor and HAT staff

The grace period is set in **Hatix Settings → Verification grace days**, default 30. Set it to **0** for no grace period: the badge is removed the day after `hat_verified_until`. During the grace period the badge still shows.

Once the tick is gone, the distributor's listings disappear from hotels and they can't publish, as for any unverified distributor today.

## Notifications

All notifications are in-app and also emailed, following the 2026-12-12 decision:

- **To HAT staff:**
  - a request was sent for review
  - a distributor's badge expired
- **To the distributor:**
  - their request was approved, rejected or revoked
  - their badge expires in 30 days or in 7 days
  - their badge expired

## Distributors verified today

A migration patch creates an Approved request (type New, note "verified before this process") for every distributor that is already verified. It sets `hat_verified_until` to one year after the release. The distributors verified today are test data, so no one has to apply again.

## Not in this step

- **Automatic NIPT check:** only if the business register offers an API.
- **Complaints and on-time delivery data:**
  - a complaints record
  - the actual delivery date on orders
  - complaint and on-time rates on the review form
- **Thresholds and warnings** on those figures. Even then, staff decide on revoking, not the app.
- **An ERPNext invoice for the yearly fee.**

## Acceptance

1. A distributor without a badge or an open request sees *Apply for Verified by HATix*. A distributor can't have two open requests.
2. Only PDF and JPG files up to 10 MB are accepted. Hotels and other distributors can't open them.
3. A request can be sent with any documents or none; uploaded files still follow rule 2.
4. A distributor can't edit the checklist, approve, reject or revoke.
5. Approve fails until all four checks are ticked. It then ticks `hat_verified` and sets `hat_verified_until` one year ahead, or one year after the old date for an early renewal.
6. Reject and Revoke fail without a reason, and the distributor sees the reason.
7. A rejected request can be edited and sent again.
8. Reminders go out 30 and 7 days before expiry. The badge is removed after the date plus the grace days, and the listings are then hidden from hotels.
9. `hat_verified` can't be ticked on the Supplier by hand.
10. Distributors already verified keep their badge, with an approved request and a date one year after the release.
11. With grace days set to 0, the badge is removed the day after `hat_verified_until`.
12. Changing the badge name in Hatix Settings changes it on the profile, the product cards, the field labels, the dashboard button and the notifications.

## Badge name

The badge's name is set in **Hatix Settings → Verification badge name**, default *Verified by HATix*. The app uses that one setting everywhere it shows the name:
- the badge on the distributor profile and on product cards
- the field label on the Supplier and the request
- the dashboard button (*Apply for …*)
- notifications

The name is translated like other text, so an Albanian translation can be added for it.

The public website's marketing text is not covered by this setting. It is edited separately in `hat/website/content.py`.

## Decisions (2026-12-14)

1. **Grace period:** configurable in Hatix Settings, default 30 days; 0 means none.
2. **Fee timing:** the yearly fee is paid before the review. It is the fourth check, so it also covers the audit cost when the application is rejected.
3. **Distributors verified today:** they are test data. The migration gives them an approved request and one year from the release.
4. **Name:** configurable in Hatix Settings, default *Verified by HATix*.
5. **Documents:** none are required to send a request; HAT staff decide whether the documents are enough.

## Open questions

1. **Fee amount:** the fee is not decided yet. If it is fixed, it can be shown to the distributor when they apply.
