# Hatix website

Status: built on `hatix_website`, awaiting HAT review · Decided with HAT on 2026-11-29

## Goal

Hatix needs a public face: a website that explains the marketplace to hotels and distributors and lets them ask to join. Until now the site opened straight on the login page and every account was created by hand.

## Decisions

| Question | Decision |
|---|---|
| What it is | Marketing site with sign-up: public pages, a *Join* form that HAT staff approve, and *Log in* into the desk |
| Language | Albanian first, English as a switch (EN / AL) |
| Where | Inside the HAT app (Frappe `www/` pages): one deploy, shared login, sign-ups saved in the database |
| Pages | Home, For hotels, For distributors, About, Contact, Join, Terms, Privacy, Cookies |
| Look | The style of neritan.tech: light slate background, Geist Sans, bold headings, white cards with thin borders, dark icon tiles, pill buttons with an indigo → purple gradient, a short dark bar under section titles, soft pastel circles, EN / AL toggle |
| Catalogue | Not public. No prices, listings or distributor names on the website; the marketplace stays behind the login |

## Pages

| URL | Content |
|---|---|
| `/` | Hero (what Hatix is, *Join as a hotel*, *Join as a distributor*), the problem it solves, how it works in 3 steps, what hotels get, what distributors get, trust (verified distributors, Hatix-checked certificates, ratings from real orders), call to action |
| `/hotels` | For hotels: search and compare offers, product facts (allergens, certificates, documents), quote requests with sealed quotes, one cart for several distributors, partnership discounts, ratings; FAQ |
| `/distributors` | For distributors: listings as your marketing, reach hotels, quote requests in your categories, orders and notifications, insights (views, completeness); FAQ |
| `/about` | About Hatix and HAT (the Hospitality and Tourism Academy) |
| `/contact` | Contact form, plus the email, phone and address set in *HAT Settings* (shown only when set) |
| `/join` | Join form; `?as=hotel` or `?as=distributor` picks the type |
| `/terms`, `/privacy`, `/cookies` | Legal pages. **Draft text, to be approved by HAT (and a lawyer) before launch** |

Frappe's own `/about` and `/contact` are replaced by the HAT pages. `/login` stays Frappe's.

Every page has the navigation (logo, Hotels, Distributors, About, Contact, *Log in*, *Join*), the EN / AL toggle and a footer (pages, legal, contact, ©). A logged-in user sees *Open Hatix* (→ `/desk/hatix`) instead of *Log in* and *Join*.

**Language:** Albanian unless the visitor chose English. The toggle saves the choice in the `preferred_language` cookie and reloads; `?_lang=en` or `?_lang=sq` also works (for links). The pages are never cached server-side, since the same URL serves both languages. All website text lives in `hat/website/content.py`, one block per language.

**Home page:** `/` always shows the website, for guests and logged-in users alike (they see *Open Hatix*). Logging in, setting a password, or opening `/login` while logged in still lands in the desk.

## Join requests

New DocType **HAT Join Request** (staff only):

| Field | Notes |
|---|---|
| Join as | Hotel / Distributor |
| Business name, City, Country (default Albania) | |
| NIPT | required: a letter, 8 digits and a letter (e.g. L12345678A); spaces and dashes are removed. Staff check it is active before approving; it becomes the Tax ID of the hotel or distributor |
| Contact: first name, last name, email, phone, role in the business | |
| Hotel: stars, number of rooms, type | only for hotels |
| Distributor: what you supply (text), regions you deliver to (text) | only for distributors |
| Message | optional |
| Language | the website language at the time, used for emails later |
| Accepted terms and privacy (date) | required to send |
| Status | New → Approved / Rejected |
| Hotel (Customer) / Distributor (Supplier), User | filled on approval |
| Rejection reason | |

**On the website:** the form checks the required fields, then shows *"Thank you. We'll contact you within two working days."* Nothing on the page tells whether the email already has an account, so the form can't be used to find out who is a member. A hidden honeypot field and a rate limit (5 per hour per IP) keep bots out.

**For staff:**
- The Hatix sidebar has a new *Website* section: Join Requests, Contact Messages.
- Every HAT Staff user gets a notification for each new request.
- **Approve** (button on New requests):
  - creates the hotel (Customer, group Hotel) or the distributor (Supplier, group Distributor, *not verified*: staff verify it as today);
  - creates the user with the Hotel or Distributor role, linked to it;
  - Frappe emails the welcome link to set a password.
  - If the email already has a user, or the NIPT already belongs to a hotel or distributor, approval stops and says so.
- **Reject** asks for a reason and stores it. No email is sent automatically.

## Contact messages

New DocType **HAT Contact Message** (staff only): name, email, subject, message, language, status (New / Replied / Closed). Same honeypot and rate limit. Staff get a notification for each new one and reply by email from the document.

**Kept for 12 months:** a daily job deletes join requests that didn't lead to an account (New or Rejected) and contact messages once they are 12 months old, as the privacy policy says. Approved requests stay: they record how the hotel or distributor joined.

## HAT Settings

New section *Website*: contact email, phone, address, legal entity name (used in the legal pages). Empty fields are not shown.

## Privacy

The website sets no analytics or tracking cookies and loads nothing from other sites: fonts and images are served by Hatix. The only cookies are Frappe's session cookies and the language choice, so no cookie banner is needed. The privacy page explains what the forms store and why.

## Acceptance criteria

1. A guest opening `/` sees the Albanian home page; EN switches every page to English and the choice stays.
2. Every page works on a phone (360 px) and a desktop.
3. Sending the join form creates a HAT Join Request and notifies HAT staff; the visitor sees the thank-you message.
4. Approving a hotel request creates the Customer and a Hotel user linked to it; the person gets the welcome email and, after setting a password, lands in Hatix as that hotel. The same for a distributor (not verified).
5. Sending the contact form creates a HAT Contact Message and notifies HAT staff.
6. A logged-in user opening `/` sees the website with *Open Hatix*; logging in still lands in the desk.
7. No public page shows prices, listings or distributor names.

## Open questions for HAT

1. The text, especially About HAT and the legal pages: drafts to replace or approve.
2. Contact details for HAT Settings.
3. Should approval mark a distributor verified straight away?
4. A custom domain for the website (e.g. hatix.al)?
