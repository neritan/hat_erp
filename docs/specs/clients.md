# Clients beyond hotels (HAT-133)

Until now every buyer on Hatix was a hotel. Buyers can now be hotels, restaurants, bars, caterers
and other HoReCa businesses. Hatix calls them **clients** (Albanian: **klient**).

## Decisions

| Topic | Decision |
|---|---|
| Name | The interface says **Client / Klient** wherever it said Hotel. |
| Classification | Two levels: **Sector**, and **Type** under it. |
| Type-specific details | Stars and rooms only for accommodation; seats for every sector except Other. |
| Distributors | A distributor chooses the sectors it serves. Quote requests and the marketplace respect it. |
| Filters and reports | Clients, quote requests, orders and reports can be filtered by sector and type. |
| Depth | **Labels only**, except customer groups (below). Internal ids stay: the role `Hotel`, the User field `hat_hotel`, the Customer fields `hat_*`. |
| Customer groups | Commercial is the parent; under it one group per sector, named like the sector. |

## Sectors and types

Sectors and types are records (`HAT Client Sector`, `HAT Client Type`), so staff can add a type
without a release. Hatix creates these on install:

| Sector | Types | Stars and rooms | Seats |
|---|---|---|---|
| Hotel & Accommodation (Akomodim) | Hotel, Resort, Boutique Hotel, Apartments, Guesthouse, Hostel | yes | yes (restaurant seats) |
| Restaurant & Bar (Restorant & Bar) | Restaurant, Bar, Café, Fast Food, Beach Club | – | yes |
| Catering & Events (Catering & Evente) | Catering, Event Venue, Wedding Hall, Canteen | – | yes (guests) |
| Other (Tjetër) | Other | – | – |

## Customer groups

```
All Customer Groups
└─ Commercial
   ├─ Hotel & Accommodation
   ├─ Restaurant & Bar
   ├─ Catering & Events
   └─ Other
```

- A **client** is a customer in one of these groups (`hat.clients.is_client`). Each HAT Client
  Sector records its group; a new sector gets a group named like it under Commercial.
- Group and sector always agree: choosing a sector sets the group, and choosing a sector group
  sets the sector (on the form and on save).
- Customers in other groups (Individual, Government...) are not clients: they can't order, ask
  for quotes or have client users.
- ERPNext features per customer group (price lists, pricing rules, reports) now work per sector.

## Data

- **Customer** (in a client group): new `hat_client_sector` (Link HAT Client Sector). The form requires
  it; a client saved without it in another way (imports, scripts) becomes Hotel & Accommodation, as
  every client was before. A type alone fills in its sector.
  `hat_hotel_type` becomes a Link to HAT Client Type, labelled **Type**, limited to the sector's types.
  `hat_star_rating` and `hat_number_of_rooms` show only for a sector with stars and rooms. New
  `hat_seats` (Int, "Seats"). The section "Hotel Details" becomes "Client Details".
- **HAT Join Request**: the same fields (sector, type, stars, rooms, seats). `join_as` is now
  `Client` or `Distributor` (old requests are moved from `Hotel`). Approving a client still gives
  the user the `Hotel` role.
- **Supplier** (group `Distributor`): new `hat_sectors_served` (Table MultiSelect of sectors).
  **Empty means every sector**, so today's distributors keep serving everyone. The distributor
  profile shows it as "Serves".
- **HAT Quote Request**, **HAT Order Request**, **HAT Quote**: `client_sector` and `client_type`,
  fetched from the client, read-only, standard filters.

## Rules

1. A type must belong to the client's sector.
2. **Marketplace:** a client user sees only offers from distributors that serve the client's
   sector. Adding to the cart and sending an order request refuse a distributor that does not.
   Staff see everything.
3. **Quote requests:** an Open request reaches only distributors that serve the client's sector
   (on top of the category match). A Selected request can invite only such distributors.
   The reach count before publishing follows the same rule.
4. The gate stays in one place, next to `receiving_distributors`, so contracts can plug in later.

## Labels

- Desk, pages, sidebar, notifications, reports and emails: Hotel → Client, Hotels → Clients,
  "Hotel Profile" → "Client Profile", etc. Albanian: Hotel → Klient.
- Reports: "Orders by Hotel" becomes "Orders by Client", with Sector and Type columns and filters.
  Quote Requests and Sales by Distributor get Sector and Type filters.
- Public website: it already speaks of **HoReCa** businesses. The join form now asks for sector
  and type (stars and rooms, or seats, as the sector needs). The few texts that still named hotels
  as the only buyers now say HoReCa: the artists text, section 5 of the terms, the liability
  sentence and one privacy sentence.
- The role is still called `Hotel` in the User form (internal id).

## Existing data

The old single group `Hotel` is renamed to Hotel & Accommodation (its clients go with it) and moved
under Commercial, which becomes a group. The other sector groups are created next to it, reusing
an existing group with the sector's name (on dev: Other). Each client then moves to its sector's
group. Groups made by hand that match no sector (on dev: Horeca, Restaurant) are left alone.

The patch `clients_beyond_hotels` does this on migrate. Customer's Type was a Select; Frappe
refuses to change a custom field's type, so the patch switches it to a Link before the fields are
updated (both store the type's name).

Existing clients get sector Hotel & Accommodation. A client whose old Property Type was Restaurant
or Bar gets sector Restaurant & Bar with that type. Every other old type keeps its value as the type.
