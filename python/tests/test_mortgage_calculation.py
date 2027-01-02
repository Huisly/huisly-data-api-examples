from __future__ import annotations

from dataclasses import asdict

import pytest

from huisly_examples.client import HuislyApiError
from huisly_examples.mortgage_calculation import calculate
from tests.conftest import MockApi, Reply, fixture
from tests.test_schema import validator


def test_sends_whole_euros_and_gives_euros_back(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("mortgage-calculation")))
    result = asdict(
        calculate(
            mock_api.client(),
            price_euros=425_000,
            nominal_rate_percent=4.2,
            incomes_euros=[54_000, 38_000],
            own_money_euros=40_000,
        )
    )
    request = mock_api.requests[0]
    assert (request.method, request.path) == ("POST", "/data/v1/mortgages/calculate")
    assert request.body == {
        "priceEuros": 425_000,
        "nominalRatePercent": 4.2,
        "fixedYears": 10,
        "buyers": [{"incomeEuros": 54_000}, {"incomeEuros": 38_000}],
        "ownMoneyEuros": 40_000,
    }
    assert validator("CalculateMortgageRequest").is_valid(request.body)
    assert result.pop("notice")
    assert result == {
        "status": "fits",
        "rules_year": 2027,
        "price_eur": 425_000,
        "loan_eur": 399_000,
        "maximum_loan_eur": 428_000,
        "monthly_payment_eur": 1951,
        "own_money_needed_eur": 14_000,
        "own_money_short_eur": 0,
    }


def test_leaves_out_what_was_not_given_and_passes_on_a_refusal(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("error-mortgage-request"), 400))
    with pytest.raises(HuislyApiError) as refusal:
        calculate(mock_api.client(), nominal_rate_percent=4.2)
    assert refusal.value.code == "validation_failed"
    assert mock_api.requests[0].body == {"nominalRatePercent": 4.2, "fixedYears": 10}
