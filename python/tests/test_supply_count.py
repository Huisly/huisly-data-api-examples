from __future__ import annotations

import pytest

from huisly_examples.models import PlaceReference
from huisly_examples.supply_count import (
    PageLimitError,
    SupplyRow,
    count_supply,
    find_municipality,
    to_csv,
)
from tests.conftest import MockApi, Reply, fixture

AMSTERDAM = PlaceReference(slug="amsterdam-gsxxzjaz98rj", displayName="Amsterdam")


def test_follows_the_cursor_and_counts_per_district(mock_api: MockApi) -> None:
    mock_api.replies += [Reply(fixture("listings-page-1")), Reply(fixture("listings-page-2"))]
    rows, credits_used = count_supply(mock_api.client(), [AMSTERDAM], "for-sale", 10)
    assert credits_used == 2
    assert mock_api.requests[0].body == {
        "listingType": "for-sale",
        "places": [{"type": "municipality", "slug": AMSTERDAM["slug"]}],
        "limit": 50,
    }
    assert mock_api.requests[1].body["cursor"] == "eyJsaXN0ZWRBdCI6IjIwMjYtMTEtMDgifQ"
    assert [(r.district["displayName"], r.listings, r.properties) for r in rows] == [
        ("(unknown)", 1, 1),
        ("Grachtengordel-West", 3, 2),
        ("Jordaan", 1, 1),
    ]


def test_stops_at_the_page_limit(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("listings-page-1")))
    with pytest.raises(PageLimitError):
        count_supply(mock_api.client(), [AMSTERDAM], "for-sale", 1)
    assert len(mock_api.requests) == 1


def test_searches_at_most_10_municipalities_per_request(mock_api: MockApi) -> None:
    empty = {"data": [], "pagination": {"nextCursor": None, "limit": 50}}
    mock_api.replies += [Reply(empty), Reply(empty)]
    places = [PlaceReference(slug=f"m{i}", displayName=f"M{i}") for i in range(11)]
    count_supply(mock_api.client(), places, "for-rent", 10)
    assert [len(r.body["places"]) for r in mock_api.requests] == [10, 1]


def test_resolves_a_name_to_the_municipality(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("places-search")))
    assert find_municipality(mock_api.client(), "amsterdam")["slug"] == AMSTERDAM["slug"]


def test_names_what_it_found_when_no_municipality_matches(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("places-search")))
    with pytest.raises(LookupError, match=r"Grachtengordel-West \(district\)"):
        find_municipality(mock_api.client(), "Grachtengordel-West")


def test_writes_rfc_4180_csv_and_defuses_formulas() -> None:
    row = SupplyRow(
        "for-rent",
        PlaceReference(slug="a", displayName="Bergen (NH.)"),
        PlaceReference(slug="\uff1ddistrict", displayName='=HYPERLINK("x"), "quoted"'),
        2,
        1,
    )
    assert to_csv([row], "2026-12-07") == (
        "counted_on,listing_type,municipality_slug,municipality,district_slug,district,"
        "listings,properties\r\n"
        "2026-12-07,for-rent,a,Bergen (NH.),'\uff1ddistrict,"
        '"\'=HYPERLINK(""x""), ""quoted""",2,1\r\n'
    )
