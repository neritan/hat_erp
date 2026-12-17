# Distributor Contracts (HAT-134)

Status: specified, decisions of 2026-12-16 · building on `HAT-134-Distributor-contracts-with-DocuSign-signing`

## Goal

Hatix signs a contract with every distributor. Today the terms agreed with a distributor (its commission rates and reductions) are typed on the distributor form, with no record of what was signed, when, or until when.

HAT staff should manage contracts in Hatix:

- write the contract from a template;
- send it for signature through **DocuSign**, or sign it outside Hatix and upload the signed PDF;
- follow its dates and renew it before it ends.

Once Hatix turns the rule on, a distributor **sells only while it has an active contract**.

## Decisions (2026-12-16)

| Topic | Decision |
|---|---|
| Terms | The contract holds the commission terms. The active contract's terms are the ones applied to orders. |
| No active contract | The distributor can't sell. Its listings are hidden, it gets no quote requests, it can't send a quote and it can't be ordered from. This is enforced only when **Require an active contract** is on in Hatix Settings. |
| Signing | Per contract: **DocuSign**, or **Upload signed PDF** (signed on paper or elsewhere, then uploaded by staff). |
| Text | Contract templates kept in Hatix (Albanian and English) with placeholders. Hatix fills them in and makes the PDF that is signed. |
| Duration | Start and end date. Reminders before the end. Renew by creating the next contract from the current one. |
| Rollout | Require an active contract starts **off**. Every distributor gets a draft contract holding its current rates. Staff sign the contracts, then turn the rule on. |
| Distributors | Read-only: they see their own contracts, status, terms and signed PDF, and download them. DocuSign signing happens from the DocuSign email. |
| DocuSign account | None yet. Build against the DocuSign developer sandbox (demo); switch to production with settings only. |

## Actors and permissions

| Actor | Can see | Can do |
|---|---|---|
| HAT staff | All contracts and templates | Create, edit drafts, send for signature, upload the signed PDF, activate, renew, terminate, cancel; manage templates and the contract settings |
| Distributor | Its own contracts (by User Permission on its Supplier), from Signed onwards; drafts are not shown | Read and download; sign in DocuSign from the email |
| Client | Nothing | — |

## Contract (HAT Distributor Contract)

This is a new DocType, named `CTR-.YYYY.-.#####`.

| Field | Rule |
|---|---|
| Distributor | Link Supplier (group Distributor), required |
| Template | Link HAT Contract Template, required to send or print |
| Language | From the template: sq or en |
| Start Date / End Date | Required. The end date must be after the start date. Default: one year from the start. |
| Status | See the lifecycle below (read-only) |
| Signing Method | DocuSign · Upload signed PDF |
| Distributor Signer | Name and email of the person who signs for the distributor. Required for DocuSign. Defaults to the distributor's primary contact. |
| Commission Rates | Table HAT Category Commission (same table as the distributor form today) |
| Commission Reductions | Table HAT Commission Reduction (same as today) |
| Contract Text | HTML, read-only: the template filled in, frozen when the contract is sent or uploaded |
| Contract PDF | Attach (private): the PDF that was sent for signature |
| Signed PDF | Attach (private): the signed contract, from DocuSign or uploaded |
| Signed On | Date |
| DocuSign Envelope ID / DocuSign Status | Read-only, staff only |
| Renewed From / Renewed By | Links to the previous and next contract |
| Termination Date / Termination Reason | Required to terminate |
| Internal Notes | Staff only (permission level 1, not readable by distributors) |

All terms are editable only in **Draft**. After that the contract is a record of what was signed. To change the terms, staff make a new contract.

### Lifecycle

```
Draft ──Send for signature (DocuSign)──▶ Sent ──signed by all──▶ Signed ──start date──▶ Active ──end date──▶ Expired
  │                                       │ declined / voided                              │
  │                                       ▼                                                └─Terminate─▶ Terminated
  │                                     Declined / Voided  (staff can go back to Draft and send again)
  └──Upload signed PDF + Signed On──▶ Signed
Draft / Sent ──Cancel──▶ Cancelled
```

- **Signed** means signed but not yet started. It becomes **Active** on its start date (daily job, or right away when signed on or after the start date).
- **One contract at a time:** a distributor's Signed and Active contracts may not overlap in dates. The next contract can be signed in advance and starts when the current one ends.
- **Expired:** the daily job sets it the day after the end date.
- **Terminated:** staff end an Active or Signed contract early, with a date and reason.

### Buttons (HAT staff)

| Status | Buttons |
|---|---|
| Draft | Preview PDF · Send for Signature (DocuSign) · Mark as Signed (upload) · Cancel |
| Sent | Refresh Status · Void (cancels the DocuSign envelope) |
| Declined / Voided | Back to Draft |
| Signed / Active | Download Signed PDF · Renew · Terminate |
| Expired | Renew |

**Renew** creates a new Draft copied from the contract. Its start date is the day after the old end date, it runs for the same length, and it carries the same terms. Each contract links to the other. It starts without the old contract's documents, signing date, text or termination.

**Deleting:** only a Draft or Cancelled contract can be deleted; a signed contract is the record. Deleting a renewal clears *Renewed By* on the contract it renewed, so that one can be renewed again.

## Terms in force: how orders get the rates

The distributor form keeps its **Commission** tab (`hat_commission_rates`, `hat_commission_reductions`), so `hat/commission.py` doesn't change. The tab now shows the **terms in force**:

- When a contract becomes **Active**, its rates and reductions are copied to the distributor's Commission tab, with a note: *From contract CTR-2026-00012*.
- Once a distributor has had an active contract, the Commission tab is **read-only**. Terms change only through a new contract.
- Before its first contract, a distributor's tab stays editable as today, so nothing changes until contracts are signed.
- When a contract expires or is terminated and no other is active, the last terms stay on the tab. With Require an active contract on, the distributor can't sell anyway.

The rates frozen on order lines (commission.md) are unchanged.

## Selling only with an active contract

A Supplier field `hat_contract_active` (Check, read-only) is set while the distributor has an Active contract. A Supplier field `hat_contract` links that contract. Both are kept in step by the contract's status changes and the daily job.

**Require an active contract** (Check, Hatix Settings, default off). When on, a distributor **sells** only if it is verified **and** has `hat_contract_active`. When off, being verified is enough, as today. One helper, `hat.contracts.can_sell_condition()` / `can_sell(distributor)`, replaces the `hat_verified = 1` checks for selling:

- the listing permission query and `has_permission` (clients don't see the listings);
- the marketplace distributor search and filters (`verified_distributor_query`, the marketplace page);
- `receiving_distributors` (no quote requests or projects);
- adding to the cart, placing an order request, inviting the distributor to a quote request and sending a quote (refused with a clear message);
- the distributor profile page for clients ("not available");
- publishing a listing stays allowed with a warning, so the distributor can prepare.

Orders and quotes already sent are not touched.

The badge and the contract are separate. The badge says Hatix checked the business; the contract says the business agreed to Hatix's terms. Neither one replaces the other.

## Templates (HAT Contract Template)

This is a new DocType, staff only.

| Field | Rule |
|---|---|
| Template Name | Required, unique |
| Language | sq · en |
| Enabled / Default | One default per language |
| Body | Text Editor with Jinja placeholders |

The placeholders are listed on the form:

`{{ distributor }}`, `{{ nipt }}`, `{{ address }}`, `{{ city }}`, `{{ start_date }}`, `{{ end_date }}`, `{{ commission_table }}`, `{{ reductions_table }}`, `{{ default_commission_rate }}`, `{{ signer_name }}`, `{{ hatix_company }}`, `{{ hatix_signer_name }}`, `{{ contract_number }}`, `{{ today }}`.

The tables are rendered in the template's language. The PDF has a signature block for each party. DocuSign places its signature fields at fixed anchor texts in the PDF (`/sig_distributor/`, `/sig_hatix/`, written in white).

`{{ signatures }}` places both parties' signature lines (with the DocuSign anchors). Without it they are added at the end.

The install creates one template per language:

- **Albanian:** *Kontrata e Distributorit (SQ)*, HAT's marketplace contract from `hat_data/Draft_Kontrate_Marketplace_Gladi.docx` (`hat/setup/contract_templates/kontrata_marketplace_sq.html`). The text is kept as drafted, except:
  - the Operator is **Hatix sh.p.k.** instead of Gladiola Dona, person fizik (Hospitality & Tourism Academy). Its NUIS and address are still blank, waiting for the company's details;
  - the Supplier's name, NUIS, address and representative come from the contract;
  - the date of the contract (`{{ today }}`) and 15.1 (`{{ start_date }}` to `{{ end_date }}`) come from the contract;
  - 6.1 points to Annex 1 for the commission;
  - Annex 1 holds the commission tables. Products and prices are those the supplier publishes on the platform.
  - Still blank in the text: payment days (6.7) and hours to confirm an order (7.3).
- **English:** *Distributor Contract (EN)* (`hat/setup/contract_templates/distributor_contract_en.html`), a translation of the Albanian template: same articles, annex, blanks and placeholders.
- **Signature labels:** "For the Supplier" / "For the Operator" (Albanian: "Për Furnitorin" / "Për Operatorin"), the contract's own terms.

## DocuSign

- **Authentication:** JWT grant (server to server, no user login).
- **Settings:** stored in Hatix Settings, DocuSign section, System Manager only:
  - Enabled;
  - Environment (Demo or Production) → the auth and API hosts;
  - Integration Key, User ID (the API user, impersonated), Account ID;
  - RSA Private Key (Password field, encrypted);
  - Hatix Signer Name and Email (who signs for Hatix);
  - Webhook Secret (HMAC).
- **Send for Signature:**
  1. Hatix freezes the contract text and makes the PDF.
  2. It creates an envelope with the PDF and two signers in order: first the distributor signer, then the Hatix signer. The email subject and message are in the template's language.
  3. It stores the Envelope ID and sets the status to Sent.
- **Status updates:**
  - DocuSign Connect calls `hat.contracts.docusign_webhook`, a guest endpoint that verifies the HMAC signature.
  - An hourly job also asks DocuSign about every Sent contract. This catches missed webhooks and works on localhost, which DocuSign can't reach.
  - **Completed** → Hatix downloads the combined signed PDF, attaches it as Signed PDF, sets Signed On, and the status becomes Signed or Active.
  - **Declined** or **Voided** → the status of the same name, with the reason from DocuSign.
- **Void** from Hatix voids the envelope with a reason.
- **Errors:** errors from DocuSign are shown to staff and logged (Error Log). A contract that fails to send stays a Draft.
- No DocuSign library: plain REST calls with `requests` and `PyJWT`, which Frappe already ships.

## Reminders (daily job)

- 30 and 7 days before the end of an Active contract that has no signed successor, HAT staff get a notification and an email: *The contract with {distributor} ends on {date}. Renew it.*
- On the end date, the contract expires. If Require an active contract is on and no next contract starts, staff are told that the distributor has stopped selling.
- Contracts that have been Sent for more than 14 days → a reminder to staff. DocuSign sends its own reminders to the signer.

## Screens

- **Sidebar and workspace (staff):** a new *Contracts* item under Operations. A *Hatix* section at the bottom of the sidebar holds *Hatix Settings* (moved from Catalogue) and *Contract Templates*. The list shows distributor, status, start, end and signing method, plus a number card *Contracts ending in 30 days*.
- **Distributor form:**
  - The Commission tab shows "Terms from contract CTR-…" and turns read-only (see Terms in force).
  - A *Contracts* connection lists the distributor's contracts.
- **Distributor dashboard (distributor users):** a card showing the contract status and end date, with a link to the signed PDF.
- **Distributor profile (staff):** the contract status next to the badge.

## Rollout (patch)

- Creates the Contracts settings (Require an active contract = off) and the two templates.
- For every distributor that has commission rates or reductions: creates a **Draft** contract.
  - Its start date is today and it runs for one year.
  - It uses the default Albanian template and the Upload signed PDF method.
  - It holds a copy of the distributor's rates.
- Distributors without rates get no draft. Staff create one when needed.

## Acceptance criteria

1. Staff create a contract from a template. Preview PDF shows the filled-in text and the commission table.
2. Send for Signature creates a DocuSign envelope (sandbox). When both parties have signed, the hourly job or the webhook sets Signed or Active and attaches the signed PDF.
3. Mark as Signed with an uploaded PDF and a date sets Signed or Active without DocuSign.
4. A contract becoming Active copies its terms to the distributor's Commission tab. Orders use them. The tab is then read-only.
5. Two Signed or Active contracts of one distributor can't overlap.
6. With Require an active contract **off**, nothing changes for selling.
7. With it **on**, a verified distributor without an active contract:
   - has no listings visible to clients;
   - gets no quote requests;
   - can't be added to a cart or ordered from;
   - can't be invited to a quote request;
   - can't send a quote, even on a request it was invited to earlier.
   Signing a contract brings it back.
8. Expiry, the 30- and 7-day reminders and the 14-day Sent reminder run in the daily job.
9. A distributor user sees only its own non-draft contracts and the signed PDF, and never Internal Notes or the DocuSign fields. Clients see nothing.
10. Labels and messages are translated into Albanian.

## Out of scope (for now)

- Contracts with clients.
- Amendments (a change means a new contract).
- E-signature in Hatix itself.
- Billing of the yearly fee (verification.md).
