from __future__ import annotations

import pytest

from huisly_examples.client import HuislyClient
from huisly_examples.sale_estimate import (
    NOTICE,
    Ambiguous,
    Found,
    Range,
    Unavailable,
    UnknownAddress,
    estimate_sale,
)
from tests.conftest import MockApi, Reply, fixture


def test_returns_the_range_with_its_evidence(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("sale-valuation")))
    result = estimate_sale(mock_api.client(), "1015 cc", "999", house_number_addition="2")
    assert isinstance(result, Found)
    assert mock_api.requests[0].path == "/data/v1/valuations/lookup"
    assert mock_api.requests[0].query == {
        "postalCode": "1015CC",
        "houseNumber": "999",
        "houseNumberAddition": "2",
    }
    estimate = result.estimate
    assert estimate.address == "Keizersgracht 999-2, 1015CC Amsterdam"
    assert estimate.ranges == [Range("registered_area", 92, 390000, 475000, 430000, 400000, 460000)]
    assert (estimate.asking_price_eur, estimate.asking_price_vs_range) == (425000, "within")
    assert (estimate.tested_sales, estimate.share_of_tested_sales_in_range) == (105, 0.76)
    assert estimate.share_of_tested_sales_in_likely_range == 0.51
    assert estimate.ground_lease_note == "Assumes any ground lease (erfpacht) is bought off."
    assert estimate.sources == ["CBS (CC BY 4.0)"]


def test_every_estimate_says_it_is_not_an_appraisal(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("sale-valuation")))
    result = estimate_sale(mock_api.client(), "1015CC", "999")
    assert isinstance(result, Found)
    assert result.estimate.notice == NOTICE
    assert "not an appraisal (taxatie)" in NOTICE


def test_lists_the_candidates_of_an_ambiguous_address(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("error-ambiguous-address"), 409))
    result = estimate_sale(mock_api.client(), "1059XV", "49")
    assert isinstance(result, Ambiguous)
    assert [c["houseNumberAddition"] for c in result.candidates] == ["1", "2", "H"]


def test_reports_an_unknown_address(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("error-unknown-address"), 400))
    assert estimate_sale(mock_api.client(), "1015CC", "1") == UnknownAddress()


def test_reports_a_home_the_model_cannot_value(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("error-valuation-unavailable"), 400))
    assert estimate_sale(mock_api.client(), "1015CC", "999") == Unavailable()


def test_rejects_a_bad_house_number_before_any_request() -> None:
    with pytest.raises(ValueError, match="house number"):
        estimate_sale(HuislyClient("k", "http://127.0.0.1:9"), "1015CC", "99999a")
