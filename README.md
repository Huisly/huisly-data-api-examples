# Huisly Data API examples

Runnable TypeScript and Python examples for the [Huisly Data API](https://www.huisly.nl/data):
Dutch housing data as JSON, from open listings to BAG, WOZ and energy label facts per address.
Each example is one file you can read top to bottom, runs on the standard library (Node 24 or
Python 3.12+), and has tests that need no API key.

[API reference](https://docs.huisly.nl/) · [Product and pricing](https://www.huisly.nl/data) ·
[Console and API keys](https://www.huisly.nl/business)

## Quickstart

```sh
git clone https://github.com/Huisly/huisly-data-api-examples.git
cd huisly-data-api-examples
export HUISLY_API_KEY=huis_live_...   # from the console; a new organization gets 250 free credits
node typescript/src/address-check.ts 1015CC 999 --addition 2
```

Python, with [uv](https://docs.astral.sh/uv/):

```sh
(cd python && uv run address-check 1015CC 999 --addition 2)
```

## Examples

| Example | What it does | Cost | TypeScript | Python |
| --- | --- | --- | --- | --- |
| Address check | Postal code and house number in; BAG ids, newest WOZ value and registered energy label out. For intake and onboarding forms. | 2 credits; unknown or ambiguous address free | [`address-check.ts`](typescript/src/address-check.ts) | [`address_check.py`](python/src/huisly_examples/address_check.py) |
| Supply count | Open listings per wijk (CBS district) of one or more municipalities, as CSV. Run it weekly to follow advertised supply. | 1 credit per page of up to 50 listings | [`supply-count.ts`](typescript/src/supply-count.ts) | [`supply_count.py`](python/src/huisly_examples/supply_count.py) |
| Webhook receiver | Verifies the signature of listing events, stores each in a durable SQLite inbox before acknowledging, and keeps the newest state per listing. | 1 credit per started block of 10 listing events per organization, paid plans | [`webhook-receiver.ts`](typescript/src/webhook-receiver.ts) | [`webhook_receiver.py`](python/src/huisly_examples/webhook_receiver.py) |

Run the TypeScript commands below from `typescript/` and the `uv` commands from `python/`.

The API clients ([`client.ts`](typescript/src/client.ts),
[`client.py`](python/src/huisly_examples/client.py)) send `X-API-Key`, reject redirects and raise
errors with the API's `code`. They retry 429 and 5xx responses, which are free. If `Retry-After`
exceeds the 30-second wait budget, the client returns the error to the caller.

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

Only successful requests are charged. Each key has a limit per minute; past it the API answers 429
with `Retry-After`. Plans and prices: [huisly.nl/data/pricing](https://www.huisly.nl/data/pricing).

## In het Nederlands

Voorbeelden in TypeScript en Python voor de Huisly Data API, de API met Nederlandse woningdata:
een adrescheck voor een intakeformulier (BAG-id's, WOZ-waarde en energielabel bij postcode en
huisnummer), het aantal aangeboden woningen per gemeente en wijk als CSV, en een ontvanger voor
webhooks met controle van de handtekening. Documentatie staat op
[docs.huisly.nl](https://docs.huisly.nl/) (Engels); prijzen en aanmelden op
[huisly.nl/nl/data](https://www.huisly.nl/nl/data).

## License

[MIT](LICENSE). Data you get from the API comes under the API's terms and each dataset's own
attribution, not under this license.
