from __future__ import annotations

import csv
import io

import pytest

from huisly_examples.listing_search import (
    build_search,
    euros,
    search_listings,
    street_address,
    to_csv,
)
from huisly_examples.models import Listing, PlaceReference
from tests.conftest import MockApi, Reply, fixture
from tests.test_schema import validator

UTRECHT = PlaceReference(slug="utrecht-u2z6p8b4cq1n", displayName="Utrecht")


def test_builds_a_search_the_spec_accepts() -> None:
    search = build_search(UTRECHT, "for-rent", ["apartment", "house", "apartment"], 1000, 2000)
    assert search == {
        "listingType": "for-rent",
        "places": [{"type": "municipality", "slug": UTRECHT["slug"]}],
        "limit": 50,
        "filters": {
            "propertyTypes": ["apartment", "house"],
            "minPriceCents": "100000",
            "maxPriceCents": "200000",
        },
    }
    assert validator("SearchListingsRequest").is_valid(search)


def test_optional_versions_and_stays() -> None:
    search = build_search(
        UTRECHT,
        "for-rent",
        descriptions=True,
        exclude_short_stay=True,
        offered_on="pararius",
        listed_within_days=7,
    )
    assert search["filters"] == {"excludeShortStay": True}
    assert search["include"] == "descriptions"
    assert search["offeredOn"] == "pararius"
    assert search["listedWithinDays"] == 7
    assert validator("SearchListingsRequest").is_valid(search)


def test_leaves_filters_out_when_none_are_given() -> None:
    search = build_search(UTRECHT, "for-sale")
    assert "offeredOn" not in search
    assert "filters" not in search
    assert validator("SearchListingsRequest").is_valid(search)


def test_follows_the_cursor_and_pauses_between_pages(mock_api: MockApi) -> None:
    mock_api.replies += [Reply(fixture("listings-page-1")), Reply(fixture("listings-page-2"))]
    pauses: list[float] = []
    search = build_search(UTRECHT, "for-sale")
    result = search_listings(mock_api.client(), search, 5, 1.5, pauses.append)
    assert (result.pages, result.more_available, len(result.listings)) == (2, False, 5)
    assert pauses == [1.5]
    assert mock_api.requests[0].body == search
    assert mock_api.requests[1].body == {**search, "cursor": "eyJsaXN0ZWRBdCI6IjIwMjYtMTEtMDgifQ"}
    assert result.search == search


def test_refuses_a_page_cap_below_one(mock_api: MockApi) -> None:
    with pytest.raises(ValueError, match="max_pages"):
        search_listings(mock_api.client(), build_search(UTRECHT, "for-sale"), 0)
    assert mock_api.requests == []


def test_keeps_the_newest_page_when_the_page_cap_stops_it(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("listings-page-1")))
    result = search_listings(mock_api.client(), build_search(UTRECHT, "for-sale"), 1, 0)
    assert (result.pages, result.more_available, len(result.listings)) == (1, True, 3)
    assert len(mock_api.requests) == 1


def test_formats_prices_in_euros_without_float_rounding() -> None:
    assert [euros("42500000"), euros("145050"), euros("5"), euros(None)] == [
        "425000",
        "1450.50",
        "0.05",
        "",
    ]


def test_writes_one_csv_row_per_listing() -> None:
    listing: Listing = fixture("listings-page-1")["data"][0]
    assert street_address(listing) == "Keizersgracht 999-2"
    listing["bedrooms"] = None
    rows = list(csv.DictReader(io.StringIO(to_csv([listing]), newline="")))
    assert rows == [
        {
            "listed_at": "2026-11-08T16:04:46.864Z",
            "listing_type": "for-sale",
            "property_type": "apartment",
            "state": "available",
            "price_eur": "425000",
            "living_area_m2": "92",
            "bedrooms": "",
            "rooms": "3",
            "energy_label": "c",
            "address": "Keizersgracht 999-2",
            "postal_code": "1015 CC",
            "locality": "Amsterdam",
            "district": "Grachtengordel-West",
            "neighborhood": "Langestraat e.o.",
            "property_slug": "amsterdam-keizersgracht-999-2-k8d3m2p9x4qz",
            "listing_id": "0b7c7a8e-4f3e-4a51-9a39-2f1d3f5c6a10",
            "source_url": "https://www.example.com/koop/amsterdam/appartement-keizersgracht-999-2/",
        }
    ]


def test_defuses_formulas_in_csv_cells() -> None:
    listing: Listing = fixture("listings-page-1")["data"][0]
    listing["location"]["district"] = {"slug": "x", "displayName": "=1+1"}
    listing["location"]["neighborhood"] = {"slug": "y", "displayName": "  @SUM(A1)"}
    text = to_csv([listing])
    assert ",'=1+1," in text
    assert ",'  @SUM(A1)," in text
