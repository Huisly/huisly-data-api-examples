from __future__ import annotations

import pytest

from huisly_examples.address_check import (
    Ambiguous,
    EnergyLabel,
    Found,
    UnknownAddress,
    Woz,
    check_address,
    normalize_postal_code,
)
from huisly_examples.client import HuislyClient
from tests.conftest import MockApi, Reply, fixture


def test_returns_bag_ids_woz_and_energy_label(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("property")))
    result = check_address(mock_api.client(), "1015 cc", "999")
    assert isinstance(result, Found)
    assert mock_api.requests[0].path == "/data/v1/properties/lookup"
    assert mock_api.requests[0].query == {"postalCode": "1015CC", "houseNumber": "999"}
    check = result.check
    assert check.address == "Keizersgracht 999-2, 1015CC Amsterdam"
    assert check.bag_verblijfsobject_id == "0363019999999999"
    assert check.bag_nummeraanduiding_id == "0363200000999999"
    assert check.woz == Woz(585000, "2025-01-01")
    assert check.energy_label == EnergyLabel(
        "B", "2024-09-12", "2034-09-12", "Rijksdienst voor Ondernemend Nederland (RVO), EP-Online"
    )


def test_picks_the_newest_woz_value(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("property-several-woz")))
    result = check_address(mock_api.client(), "1015CC", "999")
    assert isinstance(result, Found)
    assert result.check.woz == Woz(585000, "2025-01-01")


def test_none_when_there_is_no_label_or_woz(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("property-without-label-or-woz")))
    result = check_address(mock_api.client(), "1015CC", "999")
    assert isinstance(result, Found)
    assert (result.check.woz, result.check.energy_label) == (None, None)


def test_lists_the_candidates_of_an_ambiguous_address(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("error-ambiguous-address"), 409))
    result = check_address(mock_api.client(), "1015CC", "49")
    assert isinstance(result, Ambiguous)
    assert [c["houseNumberAddition"] for c in result.candidates] == ["1", "2", "H"]


def test_reports_an_unknown_address(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("error-unknown-address"), 400))
    assert check_address(mock_api.client(), "1015CC", "1") == UnknownAddress()


def test_sends_letter_and_addition_when_given(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("property")))
    check_address(mock_api.client(), "1015CC", "999", house_number_addition=" 2 ")
    assert mock_api.requests[0].query["houseNumberAddition"] == "2"


@pytest.mark.parametrize("postal_code", ["0123AB", "1015C", "1015 CCC"])
def test_rejects_a_postal_code_that_cannot_be_dutch(postal_code: str) -> None:
    with pytest.raises(ValueError, match="postal code"):
        normalize_postal_code(postal_code)


def test_rejects_a_bad_house_number_before_any_request() -> None:
    with pytest.raises(ValueError, match="house number"):
        check_address(HuislyClient("k", "http://127.0.0.1:9"), "1015CC", "0")
