# Huisly Data API examples

Runnable TypeScript and Python examples for the [Huisly Data API](https://www.huisly.nl/data):
Dutch housing data as JSON, from open listings for sale and for rent to BAG, WOZ and energy label
facts per address. Each example is one file you can read top to bottom, runs on the standard
library (Node 24.2+ or Python 3.12+), and has tests that need no API key.

[API reference](https://docs.huisly.nl/) · [Product and pricing](https://www.huisly.nl/data) ·
[Console and API keys](https://www.huisly.nl/business)

## Dutch housing listings, without maintaining scrapers

If you build a rental alert, a property app, a market dashboard or a research pipeline, you need
housing listings data for the Netherlands you can query, not a fleet of scrapers to keep alive.
The Huisly Data API is a Dutch real estate API for that: one search over the homes currently for
sale and for rent, in one JSON format, with price, living area, rooms, energy label, photos and
location down to the neighbourhood.

Huisly gathers listings from across the Dutch housing market with search and AI, and matches them
to the official registers: the BAG (addresses and buildings), WOZ values and registered energy
labels. A matched listing carries the property it belongs to, so a home advertised twice is one
property, and you can join listings to your own address data.

Use it as a rental listings API for the Netherlands, a feed of homes for sale, or a lookup for one
address. Start with the [listing search](#listing-search) below; the
[API reference](https://docs.huisly.nl/) has every field, and
[huisly.nl/data](https://www.huisly.nl/data) has plans and a free trial.

## Quickstart

```sh
git clone https://github.com/Huisly/huisly-data-api-examples.git
cd huisly-data-api-examples
export HUISLY_API_KEY=huis_live_...   # from the console; a new organization gets 250 free credits
node typescript/src/listing-search.ts Utrecht --type for-rent --max-price 2000 --max-pages 1
```

That writes up to 50 of the newest matching rentals to `listings.csv` and `listings.json`, for
1 credit. Python, with [uv](https://docs.astral.sh/uv/):

```sh
(cd python && uv run listing-search Utrecht --type for-rent --max-price 2000 --max-pages 1)
```

## Examples

| Example | What it does | Cost | TypeScript | Python |
| --- | --- | --- | --- | --- |
| New-build projects | One page of developments and their advertised unit types. | 1 credit per page | [`new-build-projects.ts`](typescript/src/new-build-projects.ts) | [`new_build_projects.py`](python/src/huisly_examples/new_build_projects.py) |
| Listing search | Open listings of one municipality, for rent or for sale, filtered on price and property type, newest first, saved as CSV and JSON. | 1 credit per page of up to 50 listings | [`listing-search.ts`](typescript/src/listing-search.ts) | [`listing_search.py`](python/src/huisly_examples/listing_search.py) |
| Supply count | Open listings per wijk (CBS district) of one or more municipalities, as CSV. Run it weekly to follow advertised supply. | 1 credit per page of up to 50 listings | [`supply-count.ts`](typescript/src/supply-count.ts) | [`supply_count.py`](python/src/huisly_examples/supply_count.py) |
| Address check | Postal code and house number in; BAG ids, newest WOZ value and registered energy label out. For intake and onboarding forms. | 2 credits; unknown or ambiguous address free | [`address-check.ts`](typescript/src/address-check.ts) | [`address_check.py`](python/src/huisly_examples/address_check.py) |
| Neighbourhood figures | Population, households, housing stock, average WOZ, energy labels, liveability and registered crime for a municipality, wijk or buurt, next to the same figure for the area around it, as CSV. | 2 credits per place | [`place-figures.ts`](typescript/src/place-figures.ts) | [`place_figures.py`](python/src/huisly_examples/place_figures.py) |
| Sale estimate | An indicative sale-price range for a home, with how well the model did on recent sales. A model estimate, not an appraisal (taxatie). | 3 credits (beta); unknown address or no estimate free | [`sale-estimate.ts`](typescript/src/sale-estimate.ts) | [`sale_estimate.py`](python/src/huisly_examples/sale_estimate.py) |
| Mortgage rates | The nominal rates lenders ask now, for a fixed period and a loan with NHG or a share of the home's value, as CSV with source and dates. | 1 credit for all lenders; free while there are no rates | [`mortgage-rates.ts`](typescript/src/mortgage-rates.ts) | [`mortgage_rates.py`](python/src/huisly_examples/mortgage_rates.py) |
| Mortgage calculation | Loan, gross payment in the first month and own money for a price and income, by this year's Dutch lending norms. Information, not advice. | 1 credit | [`mortgage-calculation.ts`](typescript/src/mortgage-calculation.ts) | [`mortgage_calculation.py`](python/src/huisly_examples/mortgage_calculation.py) |
| Webhook receiver | Verifies the signature of listing events, stores each in a durable SQLite inbox before acknowledging, and keeps the newest state per listing. | 1 credit per started block of 10 listing events per organization, paid plans | [`webhook-receiver.ts`](typescript/src/webhook-receiver.ts) | [`webhook_receiver.py`](python/src/huisly_examples/webhook_receiver.py) |

Run the TypeScript commands below from `typescript/` and the `uv` commands from `python/`.

The API clients ([`client.ts`](typescript/src/client.ts),
[`client.py`](python/src/huisly_examples/client.py)) send `X-API-Key`, reject redirects and raise
errors with the API's `code`. They retry 429 and 5xx responses, which are free. If `Retry-After`
exceeds the 30-second wait budget, the client returns the error to the caller.

### New-build projects

```sh
node src/new-build-projects.ts
uv run new-build-projects
```

Each command calls `GET /data/v1/new-build-projects` once for projects with homes for sale in
Amsterdam. One page costs one credit. The JSON includes each project's advertised `unitTypes`
and source link. Keep that link when displaying the project. See the [sample response](fixtures/new-build-projects.json).

Huisly returns the most recently added projects first. An earlier `listedAt` from an older home
does not move the project. If `pagination.nextCursor` is present and non-null, pass it as the
only argument to the same command for the next page. Stop when it is null.

### Listing search

```sh
node src/listing-search.ts Utrecht --type for-rent --min-price 1000 --max-price 2000 \
  --property-type apartment --property-type house          # or: uv run listing-search ...
```

```csv
listed_at,listing_type,property_type,state,price_eur,living_area_m2,bedrooms,rooms,energy_label,address,postal_code,locality,district,neighborhood,property_slug,listing_id,source_url
2026-11-08T16:04:46.864Z,for-sale,apartment,available,425000,92,2,3,c,Keizersgracht 999-2,1015 CC,Amsterdam,Grachtengordel-West,Langestraat e.o.,amsterdam-keizersgracht-999-2-k8d3m2p9x4qz,0b7c7a8e-4f3e-4a51-9a39-2f1d3f5c6a10,https://www.example.com/koop/amsterdam/appartement-keizersgracht-999-2/
```

Output of the test fixtures, not a real listing.

- `--type` is `for-rent` (the default) or `for-sale`. Prices are whole euros: the monthly rent for
  a rental, the asking price for a sale. `--property-type` takes `apartment`, `house`, `room`,
  `studio` and the other types in the [reference](https://docs.huisly.nl/); repeat it for several.
- Add `--offered-on funda` or `--offered-on pararius` to require an open advert on that site.
  Both examples keep `offeredOn` on every page. Omit it for the usual search.
  Homes can appear on multiple sites. Site-specific searches exclude listings linked to withheld providers.
  Huisly is independent of Funda and Pararius.
- Try `--type for-sale --only-auctions --listed-within-days 7` for recent auction offers.
  A starting bid is separate from the asking price. `--exclude-auctions` keeps mixed offers.
  For longer rentals, add `--exclude-short-stay`. The duration in `shortStay.maxMonths` is separate
  from the rent period in `priceBasis`. With `placeOnly`, avoid treating a town as an exact address.
- Add `--descriptions` for original, Dutch and English versions in JSON. A source of `automatic`
  means a machine translation. A missing version can be null. After a webhook, repeat the search
  or use property lookup with `include=descriptions` and the property slug.
  Keep source links and respect the rights of the advertiser. The CSV columns stay the same.
- The API returns the newest listings first. `--max-pages` (default 5) caps the credits a run
  spends; when it stops the run early, the files hold the newest matches and the command says more
  are available. Pages are read one at a time, `--pause` seconds apart (default 1), and the client
  waits out a 429 as `Retry-After` asks, within its retry limit.
- `listings.json` keeps every field of each listing, with the search that produced it, and is the
  same document in both languages; `--out NAME` writes `NAME.csv` and `NAME.json` instead.
- `property_slug` names the home the listing is matched to (empty when it is not), for the property
  lookup or the sale estimate; `source_url` is the advertisement to link to. For new listings as they appear, use the
  [webhook receiver](#webhook-receiver) rather than polling.

### Address check

```sh
node src/address-check.ts 1015CC 999 --addition 2      # or: uv run address-check ...
```

```json
{
  "status": "found",
  "check": {
    "propertySlug": "amsterdam-keizersgracht-999-2-k8d3m2p9x4qz",
    "address": "Keizersgracht 999-2, 1015CC Amsterdam",
    "bagVerblijfsobjectId": "0363019999999999",
    "bagNummeraanduidingId": "0363200000999999",
    "woz": { "value": 585000, "referenceDate": "2025-01-01" },
    "energyLabel": {
      "energyClass": "B",
      "registeredOn": "2024-09-12",
      "validUntil": "2034-09-12",
      "source": "Rijksdienst voor Ondernemend Nederland (RVO), EP-Online"
    }
  }
}
```

Sample data from the API reference; the Python version prints the same fields in snake_case. An
address with several homes (49-1, 49-2, 49-H) returns
`"status": "ambiguous"` with the candidates, so the form can ask which one; that answer is free.
`woz` and `energyLabel` are `null` where no value is registered. Show the energy label's `source`
with it.

To suggest addresses while someone types, use the free address search
(`GET /data/v1/addresses/search`) and pass the chosen home's `propertySlug` to the lookup.

### Supply count

```sh
node src/supply-count.ts Amsterdam --type for-sale --out supply.csv   # or: uv run supply-count ...
```

```csv
counted_on,listing_type,municipality_slug,municipality,district_slug,district,listings,properties
2026-12-07,for-sale,amsterdam-gsxxzjaz98rj,Amsterdam,,(unknown),1,1
2026-12-07,for-sale,amsterdam-gsxxzjaz98rj,Amsterdam,grachtengordel-west-mavt2wcj84gj,Grachtengordel-West,3,2
2026-12-07,for-sale,amsterdam-gsxxzjaz98rj,Amsterdam,jordaan-p3ft6w2aqj8v,Jordaan,1,1
```

Output of the test fixtures, not real counts.

- `listings` counts listings; `properties` counts homes, so a home two agencies advertise counts
  once there. A listing without a known district is counted under `(unknown)`.
- The count is what is open on Huisly when the run reads it: a consistent measure to compare week
  by week, not a census of every home on the market.
- It reads every page, one credit per page of up to 50 listings. `--max-pages` (default 40) stops
  a run that would spend more, and then writes nothing rather than a partial count.
- Schedule it with cron or a CI schedule and keep each week's file; `counted_on` is the UTC date.

### Neighbourhood figures

```sh
node src/place-figures.ts "Langestraat e.o." Jordaan --out figures.csv   # or: uv run place-figures ...
```

```csv
place_type,place_slug,place,cbs_code,metric,unit,period_start,period_end,value,district_value,municipality_value,country_value,status,source
neighborhood,langestraat-e-o-jtvr6xz675kh,Langestraat e.o.,BU0363AC01,housing.woz_value.average,euro,2025-01-01,2025-12-31,648000,,470000,411000,,"Centraal Bureau voor de Statistiek (CBS), CC-BY-4.0; ..."
neighborhood,langestraat-e-o-jtvr6xz675kh,Langestraat e.o.,BU0363AC01,liveability.score,score,2024-01-01,2024-12-31,4.13,,,,,"Centraal Bureau voor de Statistiek (CBS), CC-BY-4.0; ..."
neighborhood,langestraat-e-o-jtvr6xz675kh,Langestraat e.o.,BU0363AC01,crime.burglary_home,count,2025-01-01,2025-12-31,3,,,,,"Politie (published by Statistics Netherlands, CBS), CC BY 4.0"
```

Output of the test fixtures (rows picked, `source` shortened), not real figures.

- One row per place per figure, in long format, so several places stack into one table for a
  spreadsheet, pandas or R. A real neighbourhood has a few hundred figures; the API leaves out a
  figure without a value.
- Name a municipality, wijk or buurt. The free place search resolves the name; when several places
  share it, the command lists them as `type:slug` (`neighborhood:centrum-...`), and you pass that.
- `period_start` and `period_end` say what each value is about: a reference date, or a year. Crime
  is the newest year; `status` is `provisional` until the police publish final numbers.
- Credit the `source` when you republish figures; the licences ask for it. For the crime rows,
  also say the data was selected per place.

### Sale estimate

```sh
node src/sale-estimate.ts 1015CC 999 --addition 2      # or: uv run sale-estimate ...
```

```json
{
  "status": "estimate",
  "estimate": {
    "address": "Keizersgracht 999-2, 1015CC Amsterdam",
    "asOf": "2026-11-19",
    "method": "woz_and_comparables",
    "ranges": [
      {
        "basis": "registered_area",
        "areaM2": 92,
        "lowEur": 390000,
        "highEur": 475000,
        "pointEur": 430000,
        "likelyLowEur": 400000,
        "likelyHighEur": 460000
      }
    ],
    "askingPriceEur": 425000,
    "askingPriceVsRange": "within",
    "groundLease": "assumed_bought_off",
    "groundLeaseNote": "Assumes any ground lease (erfpacht) is bought off.",
    "testedSales": 105,
    "shareOfTestedSalesInRange": 0.76,
    "targetShare": 0.8,
    "shareOfTestedSalesInLikelyRange": 0.51,
    "homesForSaleNearby": 2,
    "sources": ["CBS (CC BY 4.0)"],
    "notice": "Model estimate, not an appraisal (taxatie): an indicative range computed from public data, without a visit to the home. Not a valuation report."
  }
}
```

Sample data from the API reference; the Python version prints the same fields in snake_case.

**This is a model estimate, not an appraisal (taxatie).** A statistical model computes the range
from public data (WOZ values, published sales, asking prices nearby); nobody visits the home. Show
it as an indication, with its range and its `notice`, and never where a lender, a court or the tax
office needs a valuation report from a registered appraiser.

- `lowEur` to `highEur` is the range; `pointEur` the model's central figure inside it. The narrower
  `likelyLowEur` to `likelyHighEur` is aimed at half of the tested sales.
- `shareOfTestedSalesInRange` is the share of recent sales, held out from fitting the model, that
  fell inside their range; `targetShare` is what the model aims for. For the narrower range,
  `shareOfTestedSalesInLikelyRange` is measured against an aim of 0.5. Show them with the estimate.
- `groundLeaseNote` states the erfpacht assumption; show it with the range.
- An unknown address (`unknown_address`) and a home the model has no estimate for
  (`valuation_unavailable`) cost nothing; an ambiguous address lists its candidates, like the
  address check.

### Mortgage rates

```sh
node src/mortgage-rates.ts --years 10 --loan 90      # or: uv run mortgage-rates ...
```

```csv
lender,product,energy_labels,nominal_rate_percent,list_date,last_read_at,source_url
Voorbeeldbank,Basis Hypotheek,,4.12,2026-12-29,2027-01-04T08:12:31.000Z,https://www.example.com/hypotheekrente
Zonder Link Hypotheken,Basis Hypotheek,A-A++++,3.90,,2027-01-04T08:12:31.000Z,
```

Output of the test fixtures, not real rates.

- `--years` is the fixed-rate period. `--loan` is `nhg` (National Mortgage Guarantee) or the loan
  in percent of the home's value. The example keeps the rates of an annuity loan.
- One request returns the rates of all lenders, so read it once and choose from the answer: the
  endpoint has no filters.
- A list counts until `countsUntil`. The example leaves out a list past that moment. If you store
  an answer, do the same.
- Show the product name and `energy_labels` with a rate: a condition can stand in them. An empty
  `energy_labels` is the rate before any discount for the label.
- `source_url` is the lender's page. It is empty when the lender allows no link without permission;
  then name the lender only.
- Rates are nominal, not the annual percentage rate (APR, in Dutch JKP). The rows are by lender
  name. Not every lender is in the answer: `lendersShown` and `lendersKnown` say how many are.

### Mortgage calculation

```sh
node src/mortgage-calculation.ts --price 425000 --rate 4.2 --income 54000 --income 38000 \
  --own-money 40000                                  # or: uv run mortgage-calculation ...
```

```json
{
  "status": "fits",
  "rulesYear": 2027,
  "priceEur": 425000,
  "loanEur": 399000,
  "maximumLoanEur": 428000,
  "monthlyPaymentEur": 1951,
  "ownMoneyNeededEur": 14000,
  "ownMoneyShortEur": 0,
  "notice": "This calculation is an indication, not advice within the meaning of the Dutch Financial Supervision Act (Wft). ..."
}
```

Sample data from the API reference, `notice` shortened. The Python version prints the same fields
in snake_case.

- You choose the nominal rate; the API fills in none. Leave out `--price` and the API picks a
  price from the income and own money. Repeat `--income` for a second buyer.
- The answer follows the lending norms of `rulesYear`. `status` is `short` when the loan or the own
  money does not reach, and `income-not-judged` without an income.
- **This is information, not advice.** Show the `notice` with the result. A lender can decide
  otherwise.
- The request also takes NHG, the energy label, debts, a student loan, the starter exemption and
  the state pension age; see the [reference](https://docs.huisly.nl/).

### Webhook receiver

```sh
export HUISLY_WEBHOOK_SECRET=whsec_...   # shown once, when you add the endpoint in the console
node src/webhook-receiver.ts             # or: uv run webhook-receiver; listens on $PORT or 8080
```

Huisly delivers to a public HTTPS URL on port 443 or 8443, so put the receiver behind your TLS
proxy, or a tunnel while you develop, and send a test event (`webhook.ping`) from the console.
Signatures follow [Standard Webhooks](https://www.standardwebhooks.com), and the tests check
against its published test vector.

How it handles delivery, which is at least once and not in order
([`webhook-inbox.ts`](typescript/src/webhook-inbox.ts),
[`webhook_inbox.py`](python/src/huisly_examples/webhook_inbox.py)):

- It inserts the verified event into a SQLite inbox (`$HUISLY_WEBHOOK_DB`, default
  `webhooks.sqlite`) keyed on `webhook-id`, and answers 204 only after that commit. If the insert
  fails it answers 500 and Huisly delivers again. A repeat is a no-op, also after a restart.
- A worker processes the inbox in arrival order. Per event, one transaction runs your handler,
  updates the `listings` table only if the event is newer than the stored state, and marks the
  event done. A handler that throws rolls all of that back; the event is retried, up to 5 times.
- Processed ids are kept 4 days, longer than Huisly's retries of about 3 days, then pruned.

For production, keep the same steps on the database you already run: with several replicas, the
unique id and the conditional update must live in one shared database (or a queue with
de-duplication), and slow work belongs on a real job queue fed from the handler.

## Tests

No key needed. The tests run each example against a local mock of the API that serves
[fixtures](fixtures/) taken from the examples in the OpenAPI spec, and both suites validate every
fixture against the spec's schemas, so a fixture cannot drift from the real contract unnoticed.

```sh
(cd typescript && npm ci && npm run check)   # Biome, tsc --strict, node:test
(cd python && uv run ruff check . && uv run mypy && uv run pytest)
```

A [weekly job](.github/workflows/spec-drift.yml) runs both suites against the published spec.
With a key, a smoke test calls the live API (free calls only, unless you pass `--paid`, which
spends 3 credits):

```sh
HUISLY_API_KEY=huis_live_... npm run smoke                 # in typescript/
HUISLY_API_KEY=huis_live_... uv run scripts/live_smoke.py  # in python/
```

## Credits and limits

| Request | Cost |
| --- | --- |
| Balance, place search, address search | Free |
| Listing search | 1 credit per page (up to 50 listings) |
| Property lookup | 2 credits |
| Place figures | 2 credits |
| Sale estimate (beta) | 3 credits |
| Mortgage rates, all lenders | 1 credit |
| Mortgage calculation | 1 credit |

Only successful requests are charged. Each key has a limit per minute; past it the API answers 429
with `Retry-After`. Plans and prices: [huisly.nl/data/pricing](https://www.huisly.nl/data/pricing).

## In het Nederlands

Voorbeelden in TypeScript en Python voor de Huisly Data API, een API voor Nederlandse
woningdata. Voor ontwikkelaars die woningaanbod nodig hebben zonder zelf scrapers te onderhouden:
Huisly verzamelt het aanbod van koop- en huurwoningen uit de hele Nederlandse woningmarkt met
zoeken en AI, en koppelt elke woning aan de officiële registraties: de BAG, de WOZ-waarde en het
geregistreerde energielabel.

De voorbeelden: woningaanbod zoeken in een gemeente (huur of koop, op prijs en woningtype, nieuwste
eerst) en opslaan als CSV en JSON; het aanbod tellen per wijk; een adrescheck voor een
intakeformulier (BAG-id's, WOZ-waarde en energielabel bij postcode en huisnummer); cijfers over een
gemeente, wijk of buurt (bevolking, woningen, gemiddelde WOZ, leefbaarheid en criminaliteit), voor
onderzoek, gemeenten en beleggers; een verkoopwaarde-schatting, een modelschatting en geen
taxatie; de hypotheekrentes die geldverstrekkers nu vragen; een hypotheekberekening met de leennormen
van dit jaar, geen advies; en een ontvanger voor webhooks met controle van de handtekening.
Documentatie staat op
[docs.huisly.nl](https://docs.huisly.nl/) (Engels); prijzen en aanmelden op
[huisly.nl/nl/data](https://www.huisly.nl/nl/data).

## License

[MIT](LICENSE). Data you get from the API comes under the API's terms and each dataset's own
attribution, not under this license.
