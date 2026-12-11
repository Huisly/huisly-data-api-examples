from __future__ import annotations

import pytest

from huisly_examples.place_figures import find_place, get_figures, to_csv, to_rows
from tests.conftest import MockApi, Reply, fixture


def test_resolves_a_name_to_a_place_with_figures(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("places-search")))
    # "Amsterdam" is a locality and a municipality; only the municipality has figures.
    assert find_place(mock_api.client(), "amsterdam") == ("municipality", "amsterdam-gsxxzjaz98rj")
    assert mock_api.requests[0].query == {"q": "amsterdam"}


def test_takes_a_type_and_slug_without_searching(mock_api: MockApi) -> None:
    place = find_place(mock_api.client(), "neighborhood:langestraat-e-o-jtvr6xz675kh")
    assert place == ("neighborhood", "langestraat-e-o-jtvr6xz675kh")
    assert mock_api.requests == []


def test_refuses_a_type_and_slug_of_another_type(mock_api: MockApi) -> None:
    with pytest.raises(LookupError, match="is a district, not a neighborhood"):
        find_place(mock_api.client(), "district:jordaan-p3ft6w2aqj8v", "neighborhood")
    assert mock_api.requests == []


def test_lists_the_places_that_share_a_name(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("places-search-same-name")))
    with pytest.raises(LookupError) as raised:
        find_place(mock_api.client(), "Centrum")
    assert "Centrum (neighborhood in Amersfoort) = neighborhood:centrum-q7k2m9x4pd3a" in str(
        raised.value
    )
    assert "neighborhood:centrum-r8n3p2w5te6b" in str(raised.value)


def test_names_what_it_found_when_nothing_matches(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("places-search")))
    with pytest.raises(LookupError, match=r"found Amsterdam \(locality\)"):
        find_place(mock_api.client(), "Amsterdam", "district")


def test_asks_for_the_figures_by_type_and_slug(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("place-insights")))
    figures = get_figures(mock_api.client(), "neighborhood", "langestraat-e-o-jtvr6xz675kh")
    assert figures["displayName"] == "Langestraat e.o."
    assert mock_api.requests[0].path == "/data/v1/places/insights"
    assert mock_api.requests[0].query == {
        "type": "neighborhood",
        "slug": "langestraat-e-o-jtvr6xz675kh",
    }


def test_one_row_per_figure_with_the_places_around_it() -> None:
    rows = to_rows(fixture("place-insights"))
    by_metric = {row[4]: row for row in rows}
    assert by_metric["housing.woz_value.average"][4:12] == [
        "housing.woz_value.average",
        "euro",
        "2025-01-01",
        "2025-12-31",
        "648000",
        "",
        "470000",
        "411000",
    ]
    assert by_metric["energy_label.homes.labelled_share"][8] == "82.4"
    assert by_metric["liveability.score"][6:9] == ["2024-01-01", "2024-12-31", "4.13"]
    assert by_metric["crime.burglary_home"][8] == "3"
    assert by_metric["crime.burglary_home"][13].startswith("Politie (published by")
    assert by_metric["population.total"][13].startswith(
        "Centraal Bureau voor de Statistiek (CBS), CC-BY-4.0 (https://creativecommons.org/"
    )


def test_leaves_out_liveability_and_crime_when_none_is_held() -> None:
    rows = to_rows(fixture("place-insights-without-liveability-or-crime"))
    assert not [row for row in rows if not row[4].startswith(("population", "housing", "energy"))]


def test_defuses_formulas_but_keeps_negative_numbers() -> None:
    row = ["neighborhood", "s", "=cmd", "BU1", "m", "count", "", "", "-12.5", "", "", "", "", "x"]
    cells = to_csv([row]).split("\r\n")[1].split(",")
    assert (cells[2], cells[8]) == ("'=cmd", "-12.5")
