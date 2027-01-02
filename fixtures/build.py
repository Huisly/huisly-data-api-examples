"""Rebuild the fixtures from the examples in spec/huisly-data-api.json.

Every fixture is a response or webhook body the API documents, or a documented
example with fields changed to cover a case the examples lack (no energy label,
listings in several districts, a second page, places that share a name). Both
test suites validate each fixture against its schema in the spec, so an edit
that breaks the contract fails the tests.

Run from the repository root: python3 fixtures/build.py
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
SPEC = json.loads((ROOT.parent / "spec" / "huisly-data-api.json").read_text())
SCHEMAS: dict[str, Any] = SPEC["components"]["schemas"]

# fixture name -> schema name, written to index.json for the tests.
INDEX: dict[str, str] = {}


def example(schema: str, index: int = 0) -> Any:
    return copy.deepcopy(SCHEMAS[schema]["examples"][index])


def write(name: str, schema: str, body: Any) -> None:
    INDEX[name] = schema
    (ROOT / f"{name}.json").write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n")


def place(slug: str, name: str) -> dict[str, str]:
    return {"slug": slug, "displayName": name}


def listing(listing_id: str, property_slug: str | None, district: dict[str, str] | None) -> Any:
    item = example("SearchListingsResponse")["data"][0]
    item["id"] = listing_id
    item["propertySlug"] = property_slug
    item["location"]["district"] = district
    if district is None:
        item["location"]["neighborhood"] = None
    return item


def mortgages() -> None:
    # The documented lender, one that allows no link, and lists the examples have to leave out:
    # interest-only, no longer counting, and a variable rate.
    rates = example("MortgageRates")
    linked = rates["lenders"][0]
    documented = linked["lists"][0]
    interest_only = {**copy.deepcopy(documented), "product": "aflossingsvrij"}
    interest_only["repayments"] = ["interest-only"]
    ended = {**copy.deepcopy(documented), "product": "oud", "productName": "Oude Hypotheek"}
    ended["countsUntil"] = "2027-01-03T10:12:31.000Z"
    linked["lists"] += [interest_only, ended]
    unlinked = copy.deepcopy(linked)
    unlinked.update(id="zonder-link", name="Zonder Link Hypotheken", sourceUrl=None)
    label = copy.deepcopy(documented)
    label.update(labelBasis="for-energy-label", energyLabels="A-A++++", listDate=None)
    label["rates"][1]["nominalRatePercent"] = 3.9
    variable = copy.deepcopy(label["rates"][0])
    variable["period"] = {"kind": "variable", "fromYears": None, "toYears": None, "months": 1}
    label["rates"].append(variable)
    unlinked["lists"] = [label]
    rates["lenders"].append(unlinked)
    rates.update(lendersShown=2, lendersKnown=3)
    write("mortgage-rates", "MortgageRates", rates)
    write("mortgage-calculation", "MortgageCalculation", example("MortgageCalculation"))
    write(
        "error-mortgage-request",
        "CalculateMortgageBadRequestError",
        example("CalculateMortgageBadRequestError"),
    )


def main() -> None:
    page = example("NewBuildProjectsResponse")
    price = {"min": "41500000", "max": "48500000"}
    page["data"] = [
        {
            "slug": "garden-park",
            "name": "Garden Park",
            "city": "Amsterdam",
            "localitySlug": None,
            "status": "on-sale",
            "listedAt": "2026-11-15T10:00:00Z",
            "sourceUrl": "https://example.com/garden-park",
            "hasSale": True,
            "hasRent": False,
            "salePriceCents": price,
            "monthlyRentCents": {"min": None, "max": None},
            "unitsTotal": 12,
            "unitsAvailable": 8,
            "unitsUnderOption": 2,
            "unitsSold": 2,
            "deliveryYear": 2028,
            "deliveryQuarter": 2,
            "propertyTypes": ["house"],
            "unitTypes": [
                {
                    "name": "Garden house",
                    "propertyType": "house",
                    "unitsTotal": 12,
                    "unitsAvailable": 8,
                    "priceCents": price,
                    "livingAreaM2": {"min": 90, "max": 110},
                    "bedrooms": {"min": 2, "max": 3},
                }
            ],
        }
    ]
    write("new-build-projects", "NewBuildProjectsResponse", page)
    write("places-search", "SearchPlacesResponse", example("SearchPlacesResponse"))

    found = example("Property")
    write("property", "Property", found)

    bare = copy.deepcopy(found)
    bare["registeredEnergyLabel"] = None
    bare["wozValues"] = []
    write("property-without-label-or-woz", "Property", bare)

    several = copy.deepcopy(found)
    several["wozValues"] = [
        {"referenceDate": "2024-01-01", "value": 552000},
        {"referenceDate": "2025-01-01", "value": 585000},
        {"referenceDate": "2023-01-01", "value": 531000},
    ]
    write("property-several-woz", "Property", several)

    write(
        "error-ambiguous-address",
        "AmbiguousAddressError",
        example("AmbiguousAddressError"),
    )
    write(
        "error-unknown-address",
        "LookupPropertyBadRequestError",
        example("LookupPropertyBadRequestError", 2),
    )
    write(
        "error-insufficient-credits",
        "InsufficientCreditsError",
        example("InsufficientCreditsError"),
    )
    write("error-invalid-api-key", "InvalidApiKeyError", example("InvalidApiKeyError"))
    write("error-rate-limited", "RateLimitedError", example("RateLimitedError"))
    write("error-server", "ServerError", example("ServerError"))

    west = place("grachtengordel-west-mavt2wcj84gj", "Grachtengordel-West")
    jordaan = place("jordaan-p3ft6w2aqj8v", "Jordaan")
    page = example("SearchListingsResponse")
    page["data"] = [
        listing(
            "0b7c7a8e-4f3e-4a51-9a39-2f1d3f5c6a10",
            "amsterdam-keizersgracht-999-2-k8d3m2p9x4qz",
            west,
        ),
        listing(
            "1c8d8b9f-5a4f-4b62-8b4a-3a2e4a6d7b21",
            "amsterdam-keizersgracht-997-k8d3m2p9x4qy",
            west,
        ),
        listing(
            "2d9e9c0a-6b5a-4c73-9c5b-4b3f5b7e8c32",
            "amsterdam-elandsgracht-12-k8d3m2p9x4qx",
            jordaan,
        ),
    ]
    page["pagination"] = {
        "nextCursor": "eyJsaXN0ZWRBdCI6IjIwMjYtMTEtMDgifQ",
        "limit": 3,
    }
    home = page["data"][0]
    home["firstSeenAt"] = home["listedAt"]
    home["sources"][0]["hasApplicationFee"] = False
    home["auction"] = {
        "url": "https://example.org/auction/12",
        "links": ["https://example.org/auction/12"],
        "startsAt": "2027-01-21T11:00:00+01:00",
        "endsAt": None,
        "house": None,
        "startingBidCents": "30000000",
        "viewingDays": [],
        "postponed": False,
        "onlyOffer": False,
    }
    write("listings-page-1", "SearchListingsResponse", page)

    last = example("SearchListingsResponse")
    last["data"] = [
        # The same home as the first listing of page 1, listed twice (by two agencies).
        listing(
            "3e0f0d1b-7c6b-4d84-8d6c-5c4a6c8f9d43",
            "amsterdam-keizersgracht-999-2-k8d3m2p9x4qz",
            west,
        ),
        listing("4f1a1e2c-8d7c-4e95-9e7d-6d5b7d9a0e54", None, None),
    ]
    last["pagination"] = {"nextCursor": None, "limit": 3}
    write("listings-page-2", "SearchListingsResponse", last)

    insights = example("PlaceInsights")
    write("place-insights", "PlaceInsights", insights)
    bare_place = copy.deepcopy(insights)
    bare_place["liveability"] = None
    bare_place["crime"] = None
    write("place-insights-without-liveability-or-crime", "PlaceInsights", bare_place)

    # Two neighbourhoods with one name, in different municipalities.
    same_name = example("SearchPlacesResponse")
    same_name["data"] = [
        {
            "type": "neighborhood",
            "slug": f"centrum-{suffix}",
            "displayName": "Centrum",
            "parent": {
                "type": "municipality",
                "slug": f"{town.lower()}-{suffix}",
                "displayName": town,
            },
        }
        for town, suffix in (("Amersfoort", "q7k2m9x4pd3a"), ("Zwolle", "r8n3p2w5te6b"))
    ]
    write("places-search-same-name", "SearchPlacesResponse", same_name)

    write("sale-valuation", "SaleValuation", example("SaleValuation"))
    write(
        "error-valuation-unavailable",
        "LookupSaleValuationBadRequestError",
        example("LookupSaleValuationBadRequestError", 1),
    )

    mortgages()

    write("webhook-listing-created", "ListingCreatedEvent", example("ListingCreatedEvent"))
    write("webhook-ping", "WebhookPingEvent", example("WebhookPingEvent"))

    (ROOT / "index.json").write_text(json.dumps(INDEX, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
