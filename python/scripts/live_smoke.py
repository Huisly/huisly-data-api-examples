"""A smoke test against the real API, for whoever holds a key. Not part of the test suite.

HUISLY_API_KEY=huis_live_... uv run scripts/live_smoke.py           # free calls only
HUISLY_API_KEY=huis_live_... uv run scripts/live_smoke.py --paid    # plus 3 credits
"""

from __future__ import annotations

import sys

from huisly_examples.address_check import check_address
from huisly_examples.client import HuislyClient
from huisly_examples.supply_count import find_municipality


def main() -> int:
    client = HuislyClient.from_env()
    paid = "--paid" in sys.argv[1:]

    print(f"balance: {client.get('/data/v1/balance')['balance']} credits")
    utrecht = find_municipality(client, "Utrecht")
    print(f"place search: Utrecht is {utrecht['slug']}")

    found = client.get("/data/v1/addresses/search", {"q": "Domplein 29 Utrecht", "limit": "1"})
    home = next((r for r in found["data"] if r["type"] == "address"), None)
    if home is None or not home["postalCode"]:
        print("the address search found no home", file=sys.stderr)
        return 1
    print(f"address search: {home['postalCode']} {home['houseNumber']}")

    if paid:
        result = check_address(
            client,
            home["postalCode"],
            home["houseNumber"],
            home["houseLetter"],
            home["houseNumberAddition"],
        )
        print(f"property lookup (2 credits): {result.status}")
        page = client.post(
            "/data/v1/listings/search",
            {
                "listingType": "for-rent",
                "places": [{"type": "municipality", "slug": utrecht["slug"]}],
                "limit": 1,
            },
        )
        has_next = page["pagination"]["nextCursor"] is not None
        print(f"listing search (1 credit): {len(page['data'])} listing, next page: {has_next}")
    print("smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
