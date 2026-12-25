# London Pub Property Tracker

Live site: **https://chenjimeng01.github.io/pub-hunt-tracker/**

A tracker of pub / licensed premises for sale or to let across four target areas
for a pub-opening venture: **Marylebone** (W1U, W1H, W1G), **Fitzrovia** (W1T, W1W),
**Notting Hill** (W11, W2, W8) and **Primrose Hill** (NW1, NW3).
Both freehold and leasehold, no budget filter. Also tracks convertible Class E
units (restaurants/retail) — good pub sites often come to market as restaurants first.

The whole site is a single hand-maintained `index.html`. No build step.
Push to `main` and GitHub Pages redeploys automatically.

The page includes a map (Leaflet + OpenStreetMap tiles) of every listing card. Pins
are placed from each card's `data-pc` postcode, geocoded in the visitor's browser via
postcodes.io and cached in localStorage — new cards appear on the map automatically,
no coordinates to maintain. A card whose `data-pc` is only an outcode (e.g. `W1T`) is
drawn at the outcode centre as an approximate (dashed) pin, so prefer a full postcode.

Trading pubs (orange diamonds) come from `data/pubs.json`, built by
`python3 scripts/build_pubs.py` from the free FSA food-hygiene register (exact coordinates,
hygiene rating). Re-run it occasionally to refresh; hand edits in the file survive. Google
ratings are a planned next stage — see `docs/active-pubs-plan.md`.

## Refresh procedure (automated, daily)

A scheduled cloud agent refreshes the listings every morning. The procedure:

1. **Search** the web for current listings in the four areas — pubs/bars first,
   then convertible Class E units; both for-sale and to-let. Priority sources:
   - Specialist pub agents (best stock, earliest): Christie & Co
     (`christie.com/pubs-for-sale/london`), Fleurets
     (`fleurets.com/properties/pubs-and-bars.html`), AG&G (`agg.uk.com`)
   - Portals: Rightmove commercial (`.../commercial-property-for-sale/<Area>/pubs.html`
     and `.../commercial-property-to-let/...`), Zoopla commercial hospitality,
     OnTheMarket commercial.

   **Agent-direct stock is the biggest blind spot** — specialist agents often
   market pubs only on their own sites, which block direct fetching (Savills
   returns 403). Sweep them via web search each run, one query per area, e.g.:
   `site:search.savills.com pub <area>` · `"pub" "<area>" for sale Savills OR
   Christie OR Fleurets OR "licensed leisure"` · `pub freehold <area> NW1/W1/W11
   for sale 2026`. When an agent page can't be fetched, find the same listing's
   portal mirror (Rightmove/Zoopla carry most Savills licensed-leisure stock) and
   verify + link THAT. Missing agent-only listings is how The Albert (Primrose
   Hill, £2.475m, on the market for months) was initially missed.

   **Distinguish investment sales from vacant possession.** A pub freehold sold
   with a sitting tenant on an FRI lease buys the income, not the keys — tag such
   cards "Pub (investment)" and state the lease/break terms in the description.

   For each candidate capture: name/address, area, postcode, sale vs let,
   freehold/leasehold if stated, price or annual rent, size/covers, a one-line
   description, and the **direct source URL**.

2. **VERIFY EVERY LISTING — the most important stage.** Search-engine snippets lag
   the market by weeks; never trust them. For EVERY candidate (new finds AND every
   card already on the tracker), fetch its detail-page URL this run and check:
   - HTTP 404/410, or a redirect to a search-results page → **dead, exclude/remove**
   - Page says "no longer on the market", "let agreed", "sold", "under offer" → **exclude/remove**
   - Only a page that renders the specific property with an asking price/rent and
     no removed/agreed marker counts as live.

   Card source links must be **direct detail pages only** (e.g.
   `zoopla.co.uk/.../details/NNNN/`, `rightmove.co.uk/properties/NNNN`) — NEVER a
   search-results URL. Every live card gets a dated verification line in `.specs`:
   `<span class="v-ok">✓ Listing verified live 30 Jul</span>` (update the date each
   run it re-verifies).

   Tip: Zoopla search pages render server-side — enumerate them for candidate
   detail URLs, then verify each detail page individually. An area with zero
   verified listings simply has no cards: the page hides an empty area section by
   itself, so say what happened in Today's note.

3. **Dedupe** against the cards already in `index.html` (match on address + source).

4. **Edit `index.html`** — listing cards only. Do not touch the CSS, palette,
   typography, layout, Saved Searches section, or footer. Per card, match the
   existing markup exactly: `.card` with `data-area` / `data-status` attributes,
   `.card-tags` (`.tag` classes: `sale` / `let` / `freehold` / `leasehold` / `type`),
   `h3`, `.price`, `.desc`, `.specs`, `.src-link`.
   - Tag genuinely new listings by adding, as the first child of `.card-tags`:
     `<span class="tag" style="background:var(--accent);color:#fff">New</span>`
   - Remove the `New` tag from cards that carried it last run.
   - Drop listings that have clearly left the market.
   - Update the masthead "Last refreshed" date (`Thu 30 July 2026` format),
     the summary stat numbers, and each area section's `.count`.

   Every card also carries `data-pc="<postcode>"` on its `<article>` — always
   resolve the FULL postcode: if the listing doesn't publish one, extract the
   listing page's map coordinates (Zoopla embeds `"latitude"`/`"longitude"` in
   the page source) and reverse-geocode via
   `api.postcodes.io/postcodes?lon=<lng>&lat=<lat>` (free, no key). Full
   postcodes unlock property-level PropertyData checks (conservation, listed,
   planning, floor areas, £/sqft) instead of the district fallback and this button as the last
   child of `.card-foot`: `<button class="pd-btn" type="button">PropertyData check</button>`
   — it powers the on-demand PropertyData lookup (Supabase edge function
   `pubhunt-propertydata`; the page JS handles the rest, do not modify it).
   Each `.area-head` likewise keeps its `<button class="pd-btn pd-area-btn"
   type="button" data-pc="<district>">Area check</button>` (districts: Marylebone
   W1U, Fitzrovia W1T, Notting Hill W11, Primrose Hill NW1).

5. **PropertyData enrichment — MARYLEBONE LISTINGS ONLY** (user instruction: do not
   spend credits on other areas). Requires the API key in env var
   `PROPERTYDATA_API_KEY` (locally: `.env`, git-ignored — **NEVER commit the key**;
   if the env var is absent, skip this step entirely and leave existing vitals as-is).

   Base URL `https://api.propertydata.co.uk/<endpoint>?key=$KEY&postcode=...`
   Rate limit: **4 calls per 10 seconds** — sleep between calls. ~1 credit/call;
   trial account has 500 total, so enrich **new Marylebone listings only**, not
   re-checks of ones that already have a `.vitals` block.

   Per new Marylebone listing with a full postcode:
   - `/conservation-area` and `/listed-buildings` → verification rows
   - `/planning-applications` → one row only if something material is nearby
   - Skip `/valuation-commercial-sale` and `/valuation-commercial-rent` unless the
     listing states floor area (`property_type` + area params required) — never
     guess a floor area to force a valuation.

   Render results in a `<div class="vitals">` block inside the card, after `.specs`,
   before `.card-foot` (`.v-src` dated header, `.v-row` rows, `.v-flag` for consent
   warnings):

   ```html
   <div class="vitals">
     <span class="v-src">PropertyData checks · 27 Jul 2026</span>
     <span class="v-row">✓ Verified <strong>Grade II listed</strong> — <span class="v-flag">listed-building consent needed for refit &amp; signage</span></span>
     <span class="v-row">✓ Verified <strong>Portman Estate conservation area</strong> — external alterations constrained</span>
   </div>
   ```
 Keep the Marylebone
   `.area-vitals` strip's date current if you refresh area stats (crime,
   demographics, restaurants — district level; refresh at most monthly).
   Only report values the API actually returned — never invent figures.

6. **Licensing register sweep (best-effort).** Check the public premises-licence
   registers for new applications, transfers, variations, and surrenders at
   addresses in the target postcodes:
   - Westminster: `licensing.westminster.gov.uk` (current applications search)
   - Camden: `camden.gov.uk` licensing register / current licensing applications
   - RBKC: `rbkc.gov.uk` licensing register
   These are HTML pages on different systems — read them, extract anything at a
   pub/bar address in W1U/W1H/W1G/W1T/W1W/W11/W2/W8/NW1/NW3, and note it in the
   commit summary. A licence **surrender or transfer** at a pub address is a
   strong lead — flag it prominently. If a register is down or unsearchable,
   skip it and say so; do not guess.

7. **Rebuild the listing history**: `python3 scripts/build_history.py` (no network, a
   few seconds). It rewrites `data/history.json` — first-seen dates, price changes,
   last direct check and departures — which the page shows on every card and in the
   "Recently left the tracker" section. Commit that file with `index.html`.

8. **Commit and push** to `main` with message `refresh: <date> — N listings, M new`.

### Quality bar — a professional-grade insights tool for the buyer

The reader is the person looking to take a site, not an agent selling one.

Judge every card as a property professional comparing sites would. A card is complete
only when it states, from the listing itself (never guessed):

- **Address and full postcode** (`data-pc` — an outcode-only card cannot be mapped,
  compared or checked properly; resolve it or say in the card why it is confidential).
- **Deal**: for sale / to let, freehold / leasehold, and for a let the quoted **annual
  rent** as the headline figure, with any premium in the small print after it — write
  `/ yr` straight after a rent so the page can work out rent per sq ft.
- **Floor area** as `<strong>Size:</strong> N sq ft` (total, and which floors).
- **Use class / licence position** and, for a lease, **term remaining, breaks and reviews**.
- **Who is marketing it** (agent name in the description or source link label).
- **One verification line of at most ~25 words** — what was checked, where, when. Run
  diaries ("eighth run where…") do not belong on the page; put them in the commit message.

Fill gaps on existing cards as you re-verify them, not only on new ones.

### Design system (do not restyle)

The page follows Apple's interface principles, set once in the `<style>` block:

- **Type** — the system font, sizes in `rem`, tight tracking and leading on large text.
- **Surfaces** — rounded cards on a grey page, separated by soft shadow, not borders.
  Colour is kept for meaning (sale, let, confirmed, unconfirmed) and for things you can press.
- **Toolbar** — search, the filters, view and sort sit in one translucent bar that floats
  over the listings while you scroll. Filters are segmented controls with a sliding thumb.
  Sort is its own labelled blue control and is always on screen; on a phone the filters
  open from a "Filters & view" button rather than scrolling sideways. Controls sit in
  reading order (search, sort, then the filters) so the keyboard order matches. Choosing
  a filter while the bar floats brings the start of the results back under it, and every
  jump to a card lands with the card's top just below the bar.
- **Motion** — one critically damped curve (`--spring`); controls answer on the press.
  Reduced motion, reduced transparency, high contrast and dark mode are all handled.

When refreshing, add or edit cards with the existing classes only. Never add inline
styles (the one exception is the `New` tag in step 4 above), new colours, borders or font sizes.

### Today's note (rewrite every refresh)

The first thing on the page is the "Today's note" block. Its Latest and Highest potential
lists are built by the page script, but the opening paragraph is yours to write each run:

`<p class="brief-note" id="refresh-note" data-date="YYYY-MM-DD">…</p>`

- Set `data-date` to today's date (the same day `build_history.py` stamps; it stamps
  today even when no listing changed, so run it on every refresh and only as part of one). The page hides
  a note whose date is not the latest refresh, so a stale note never shows.
- Two or three sentences, plain and factual: what is new and worth a call today (true pubs
  and bars first), what came off, and what could not be confirmed. Name the listings.
- No sales language and nothing you did not verify this run.

### What the page derives from the cards (do not hand-maintain)

The page script adds these to each card at load time — never write them into the markup:

- **Check badge**, read from the first words of the card's `.v-ok` line. Start it with
  `✓ Listing verified live <date>` **only** when the listing's own detail page was opened
  this run and showed the property as available. A sighting in search results is
  `✓ Re-sighted in search <date>` (badge: "Seen in search results only"); anything
  doubtful starts with `⚠` (badge: "Unconfirmed — ring the agent"). Be strict: a card
  wrongly marked verified is how 4 Erskine Road stayed on the page after it had gone.
- **Time on tracker and price moves**, from `data/history.json`. A listing is identified
  by its `.src-link` URL, so keep the same URL from run to run where possible; if the link
  must change, keep the `h3` unchanged in that run so the history carries over.
- **Pipeline stage and notes** (Shortlist / Agent contacted / Viewing booked / Offer in /
  Passed) — the user's own, stored in their browser, keyed by the same URL.
- **Trading pubs within ~300 m**, from `data/pubs.json`, for cards with a full postcode.
- **Headline numbers, area counts and rent per sq ft** are counted from the cards when the
  page loads (the static numbers in the markup are only a fallback — still keep them right).
- **Schedule view, CSV export, search and Today's note** all read the same
  card fields, so consistent wording on the cards is what keeps them clean.
- **Market insights** — a by-area table (listings tracked, pubs and bars, typical asking
  rent per sq ft, new this week, how many left recently, and how quickly half of those
  went) and a "Room to negotiate" list (asking figure cut to its lowest yet in the last 60
  days, or 90+ days on the tracker). The limits of each figure are stated under the table:
  keep that note honest if the method changes. There is no agent desk, fee estimate or
  client report: do not add them back.

### Known gone — do not re-add

Listings the user knows have gone even though old agent pages are still indexed. Never
re-add these from a search sighting; only a freshly opened detail page showing the
property as newly available overrides this list.

- **4 Erskine Road, NW3 3AJ** (ex-Manna; Pearl & Coutts / CDG Leisure) — taken by another
  party, reported by the user 24 Dec 2026.
- **32 Bryanston Street, W1H** (Rightmove 159854345), **The Golden Lion, 88 Royal College
  Street** (Rightmove 136319153) and **The Camden, 65 Crowndale Road, NW1** (Rightmove
  138889337) — all three pages returned HTTP 410 "removed by the agent" on 24 Dec 2026.
- **6 Chepstow Road, W2** (OnTheMarket 14310409) — detail page redirects to the homepage,
  24 Dec 2026.
- **14 Charlotte Street, W1T 2LX** (Rightmove 773378649268624) — marked "Under offer",
  24 Dec 2026. Re-add only if that marker comes off.
- **59 Great Titchfield Street, W1W 7PW** — LDG's Rightmove listing 736625936780241 is
  marked "Under offer" (25 Dec 2026), although a second Rightmove page for the same unit
  (87926724) still reads "Available". Re-add only if the marker comes off.
- **Savills withdrawals, 25 Dec 2026** — each detail URL now redirects to a search page
  with `?IsRemoved=yes`: 68–69 Welbeck Street (gb1134l144644), 9–10 Market Place
  (gb1134l198864), 36 Charlotte Street (gb1134l236600), 12 Blenheim Crescent
  (gb1134s204946), 2 Notting Hill Gate (gb1134l205231), 56 Westbourne Grove
  (gb1134l304627). The Albert (gb0456s336856) redirects the same way but its Rightmove
  page 169464764 is still up — the card stays, flagged, until Savills is rung.
- **The Old Grey, 28 Maple Street** (Rightmove 146640005 — "couldn't find the property"),
  **1 Denbigh Road** (Zoopla 71778442), **Notting Hill Gate investment** (Zoopla/
  PrimeLocation 73396289), **22 Pembridge Road** (Zoopla 71635231) and **105 Parkway**
  (Zoopla 68445434) — all redirect to a search page, 25 Dec 2026. **The Elephants Head**
  (Fleurets LA-323779) — particulars no longer served, 25 Dec 2026.

### Which sites can be opened directly

The cloud environment allows these listing hosts (checked 24 Dec 2026). Fetch detail pages
with `curl -L` and a normal browser User-Agent:

- **Open fine:** `www.rightmove.co.uk` (a removed listing returns **HTTP 410**; ignore the
  "has been removed by the agent" string in the page source, it is in every page — trust
  the status code and the visible "Under offer / Let agreed" tag next to the price),
  `www.onthemarket.com` (a dead listing redirects to the homepage), `www.fleurets.com`,
  `www.pearl-coutts.co.uk`, `www.restaurant-property.co.uk`, `api.postcodes.io`.
- **Refuse automated requests (403 / bot check):** PrimeLocation, LoopNet, AG&G, RIB, and
  Zoopla by `curl`. For cards that link to these, look for a Rightmove, Zoopla or
  OnTheMarket mirror of the same listing and verify that instead.

What worked on 25 Dec 2026 (use these before falling back to web search):

- **Zoopla opens through the WebFetch tool** (not `curl`). A dead listing silently
  redirects to an area search page, so ask whether the page is a single listing. A
  PrimeLocation listing has a Zoopla twin with the same numeric ID. Hospitality searches:
  `zoopla.co.uk/{for-sale|to-rent}/commercial/hospitality/<area>/` — read the IDs off them,
  then open each detail page. Detail pages carry latitude/longitude for the postcode.
- **Savills** (`search.savills.com/property-detail/<id>`) opens with `curl`: a live listing
  returns its own page; a withdrawn one redirects to `…?IsRemoved=yes`. London stock:
  `/list/commercial/property-{for-sale|to-let}/leisure/england/london` (`__NEXT_DATA__`).
- **Rightmove search** by outcode: `/commercial-property-{to-let|for-sale}/<OUTCODE>.html?page=N`
  — listings are in `window.__staticRouterHydrationData` (status `UNDER_OFFER` shows here).
  The lists are incomplete, so absence proves nothing. A dead detail page can also return
  HTTP 200 with "we couldn't find the commercial property".
- **OnTheMarket search**: `/{for-sale|to-rent}/commercial/property/<outcode>/` (`__NEXT_DATA__`).
  It carries part of LoopNet's stock with the LoopNet ID, but its detail pages redirect to
  LoopNet (blocked) — a hit there is a search sighting, not a page check.
- **Fleurets**: a live listing's `/filepdfs/LA-NNNNNN.PDF` returns 200; a withdrawn one 406.
- Not reachable at all (network policy): Stonegate, JLL, Langham Estate, Portman Estate,
  Medway & Law, Proplist, Sotheby's, CDG Leisure, Davis Coffer Lyons.

## Off-market signals architecture

The tracker page has a Signals section that loads live (cached 24h) from the
Supabase edge function `pubhunt-signals`:

- **`{action: "planning"}`** — queries PlanIt (free, no key) for planning
  applications within ~1km of each area centre, rolling 56-day window, filtered
  to pub/licensed-use relevance. Classes: `possible-exit` (pub + residential
  conversion terms — a freeholder heading for the door), `use-change` (change of
  use involving licensed/restaurant/Class E/sui generis), `activity` (other).
- **`{action: "companies"}`** — Companies House watch over `pubhunt_watchlist`
  (Supabase table; human-readable copy in `watchlist.json`, built from the FSA
  food-hygiene register's pub/bar premises in the four areas). Flags non-active
  status, overdue accounts/confirmation statements. Needs the **live** CH API
  key in Vault (`COMPANIES_HOUSE_API_KEY`, read via service-role-only RPC
  `pubhunt_get_ch_key`). Watchlist rows need `company_number` populated —
  match operators conservatively and curate by hand; wrong matches are worse
  than missing ones.

Both API keys live in Supabase Vault — **never in this public repo**.
The scheduled agent should mention notable new signals in its final summary.

### Hard rules

- Only **real listings actually found this run**, each with a real working source
  URL. Never invent a listing, address, price, or link.
- If an area turns up nothing new, keep its existing listings and just refresh the date.
- POA = price on application.
- Keep the four area sections in the markup even if one has no cards (the page hides an
  empty one; explain it in Today's note).
