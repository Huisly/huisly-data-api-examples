from __future__ import annotations

from datetime import datetime

import pytest

from huisly_examples.mortgage_rates import Loan, get_rates, main, to_csv, to_rows
from tests.conftest import MockApi, Reply, fixture

NOW = "2027-01-04T12:00:00Z"
LINK = "https://www.example.com/hypotheekrente"


def rates(years: int, loan: Loan, now: str = NOW) -> list[list[str]]:
    rows = to_rows(fixture("mortgage-rates"), years, loan, datetime.fromisoformat(now))
    return [[row[0], row[2], row[3], row[6]] for row in rows]


def test_asks_for_everything_once(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("mortgage-rates")))
    assert get_rates(mock_api.client()) == fixture("mortgage-rates")
    request = mock_api.requests[0]
    assert (request.method, request.path, request.query) == ("GET", "/data/v1/mortgage-rates", {})


def test_keeps_annuity_rates_of_lists_that_count() -> None:
    assert rates(10, "nhg") == [
        ["Voorbeeldbank", "", "3.79", LINK],
        ["Zonder Link Hypotheken", "A-A++++", "3.79", ""],
    ]
    assert rates(10, 90) == [
        ["Voorbeeldbank", "", "4.12", LINK],
        ["Zonder Link Hypotheken", "A-A++++", "3.90", ""],
    ]


@pytest.mark.parametrize(
    ("years", "loan", "count"), [(10, 80, 0), (10, 80.5, 2), (10, 90.5, 0), (20, 90, 0)]
)
def test_loan_classes_and_periods(years: int, loan: float, count: int) -> None:
    assert len(rates(years, loan)) == count


def test_gives_nothing_once_the_lists_no_longer_count() -> None:
    assert len(rates(10, 90, "2027-01-05T10:12:31Z")) == 2
    assert rates(10, 90, "2027-01-05T10:12:32Z") == []


def test_writes_csv() -> None:
    rows = to_rows(fixture("mortgage-rates"), 10, 90, datetime.fromisoformat(NOW))
    lines = to_csv(rows).split("\r\n")
    assert lines[0] == (
        "lender,product,energy_labels,nominal_rate_percent,list_date,last_read_at,source_url"
    )
    last = "Zonder Link Hypotheken,Basis Hypotheek,A-A++++,3.90,,2027-01-04T08:12:31.000Z,"
    assert lines[2] == last


@pytest.mark.parametrize("args", [["--years", "31"], ["--loan", "0"], ["--loan", "half"]])
def test_refuses_a_choice_that_cannot_be(args: list[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(args)
    assert stop.value.code == 2
