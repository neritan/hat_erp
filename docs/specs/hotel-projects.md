# Hotel Projects — Renovations, Events and Other Jobs

Status: **phase 1 built** (2026-12-15), awaiting HAT review. Builds on
[quote-requests.md](quote-requests.md) (including its variants, HAT-94/95).

## Goal
A hotel doesn't only buy products. It renovates rooms, organises a wedding or a conference, or
opens a spa. Such a need is a **project**: the hotel describes it in **parts** (*Design*,
*Bathrooms*, *Sound & lights*), with products optional, and distributors that provide services
(architects, technology companies, event organisers…) answer with a proposal: a price per part,
what's included, and perhaps a price for the whole project. The hotel asks and answers questions,
arranges site visits, then gives each part to a distributor, or the whole project to one.

## Decisions (HAT, 2026-12-15)
| Topic | Decision |
|---|---|
| Who answers | The **existing distributors** that provide services; no new kind of partner. Their services are listings (*Price on Request*) in the service categories |
| Who receives a project | The hotel chooses: **Open** (every distributor matching the parts' categories) or **Selected** (only the distributors it picks, whatever their categories) |
| Gate | Today: the verified badge, as for quote requests. **Later: a contract with Hatix.** Only distributors with a contract will receive projects and quote requests and list in the marketplace. The rule lives in one function, `receiving_distributors` |
| Part without a category | Allowed. An **Open** project with such parts goes to Hatix first (*With Hatix*); Hatix sets the categories with the hotel, then publishes it |
| Budget | Optional; **distributors see it** when given |
| Questions and site visits | In phase 1 |
| Whole project | A distributor may add a price for the whole project, and may take the project **only as a whole** |

## Data model
**`HAT Quote Request`** gets:
- **Kind**: *Products* (as before) or *Project*.
- **Send To**: *Open* or *Selected*, with **Distributors** (`HAT Quote Request Distributor`).
- Project fields: **Brief**, **Where** (empty: at the hotel), **Start / End Date**, **Budget**,
  **Site Visit** (*Not needed* / *On request* / *On a set date*, with its date).
- **Parts** (`HAT Quote Request Part`): part, category (optional), description, quantity and unit
  (optional, e.g. 20 rooms), an attachment; award fields at permlevel 1 (awarded to, price, quote).
- Products stay possible in a project (optional).
- Status **With Hatix**, between Draft and Open.

**`HAT Quote`** gets **Parts** (`HAT Quote Part`: the request's part, can supply, price for the
part, what's included), **Price for the Whole Project** and **Only as a Whole**.

**`HAT Quote Question`** (`QQ-YYYY-#####`): request, kind (*Question* / *Site Visit*), asked by
(distributor), question, preferred date, status (*Open* / *Answered*), answer, answered by/on.
Read and written only through the request form's methods; HAT staff can open the list.

Attachments (plans, photos, a proposal PDF) use the form's attachments: the hotel's on the
request, the distributor's on its quote. Whoever can open the document can open its files.

## Workflow
| From | Action | To | Who |
|---|---|---|---|
| Draft | Publish (Open project with a part without category) | With Hatix | Hotel — Hatix staff are notified |
| Draft / With Hatix | Publish | Open | Hotel, HAT staff — the receiving distributors are notified |
| Open | Invite more distributors (Selected) | Open | Hotel, HAT staff — the new ones are notified |
| Open | Ask a question / ask for a site visit | Open | Distributor — the hotel is notified |
| Open / Closed | Answer | | Hotel, HAT staff — a question's answer goes to every receiving distributor, a site visit's only to the one that asked |
| Open / Closed | Award | Awarded | Hotel, HAT staff |

## Reach before publishing
**Publish** first shows who the request reaches: the number of distributors, the products and
parts **nobody on Hatix supplies yet** (with their category), the parts without a category (they
go to Hatix), and, for *Selected*, the chosen distributors that can't receive requests. The hotel
can still publish, switch to *Selected*, or ask Hatix to find companies. Served by
`HATQuoteRequest.get_reach`.

Demo: `bench --site X execute hat.setup.demo.create_service_companies` adds five service and
building companies (architect, general contractor, tiles & plumbing, floors & painting,
electrical & HVAC) with logins `demo.architect@…`, `demo.builder@…`, `demo.tiles@…`,
`demo.floors@…`, `demo.electric@…` (demo password). They are part of the full demo too.

## Rules
- A project needs a brief and at least one part. Categories must be groups without sub-groups (leaf).
- Once published, products, parts (title, description, quantity, unit) and *Send To* are locked;
  distributors can be added, not removed. A part's category can still be set.
- **Who sees a request** (distributors): Open requests whose products or parts are in their
  categories; Selected requests they are invited to; any request they quoted. Never a Draft or
  *With Hatix* one.
- **Questions**: a distributor sees its own questions and site-visit requests, and the answered
  questions of others, **without the asker's name**. The hotel and Hatix see who asked.
- **Proposal**: one row per part; a price for the whole project needs a price on every part (so
  the hotel can compare); *Only as a Whole* needs the whole-project price. The quote total is the
  sum of its parts and products.
- **Award**: each part goes to one quote (cheapest pre-selected), or the whole project to one
  quote at its whole price. A quote *Only as a Whole* can't win single parts. Every awarded part
  needs a category (commission depends on it).
- **Orders**: one per winning distributor. A part becomes a line: its category, *Part (qty): description*,
  quantity 1, its price. For the whole project, the whole price is shared over the parts in
  proportion to their part prices, so each line keeps its category and commission.

## Acceptance criteria
Automated in `hat/tests/test_hotel_projects.py` (13 tests).
- [x] A project needs parts; products are optional
- [x] An Open project with a part without category goes to Hatix (staff notified) and is published once categories are set
- [x] Open projects reach matching distributors only; Selected ones only the invited, whatever their categories
- [x] Distributors can be invited after publishing (and are notified), not removed; parts are locked
- [x] Proposal per part; whole-project price needs every part priced; Only as a Whole needs a whole price
- [x] Award per part: one order per winner, a line per part with its category and price
- [x] Whole-project award: one order, the whole price shared over the parts; an only-as-a-whole quote can't win single parts
- [x] A part needs a category before the award
- [x] Questions: shared without the asker's name once answered; site-visit answers only to the asker; only while Open
- [x] Publishing warns which products and parts reach nobody, and which chosen distributors can't receive it
- [ ] Checked in the browser as Hotel, Distributor and HAT staff

## Later phases
2. **Delivery in stages**: stages with partial payments (e.g. 30 / 40 / 30 %), progress, commission per stage.
3. **Contracts with distributors** replace the badge as the gate (see Decisions).

Open questions: should a distributor be told when Hatix sets a category after publishing that
now matches it? Should the hotel see proposals only after the deadline?
