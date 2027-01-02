"""The nominal mortgage rates lenders ask now, for one fixed period and one size of loan, as CSV.

    uv run mortgage-rates --years 10 --loan nhg
    uv run mortgage-rates --years 20 --loan 90   # a loan of 90% of the home's value

One request returns every lender and every rate, for 1 credit; the choice is made here. The rows
are by lender name: the order is no advice, and a nominal rate is not the APR (JKP).
Reference: https://docs.huisly.nl/#tag/mortgages/GET/data/v1/mortgage-rates
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Literal

from huisly_examples.client import HuislyApiError, HuislyClient
from huisly_examples.models import MortgageLoanClass, MortgageRates
from huisly_examples.supply_count import defuse_formula

# With the National Mortgage Guarantee (NHG), or the loan in percent of the home's value.
Loan = Literal["nhg"] | float
COLUMNS = (
    "lender",
    "product",
    "energy_labels",
    "nominal_rate_percent",
    "list_date",
    "last_read_at",
    "source_url",
)


def get_rates(client: HuislyClient) -> MortgageRates:
    rates: MortgageRates = client.get("/data/v1/mortgage-rates")
    return rates


def _fits(loan_class: MortgageLoanClass, loan: Loan) -> bool:
    if loan == "nhg" or loan_class["nhg"]:
        return loan == "nhg" and loan_class["nhg"]
    above, up_to = loan_class["abovePercent"], loan_class["upToPercent"]
    return loan > (above or 0) and (up_to is None or loan <= up_to)


def to_rows(
    answer: MortgageRates, years: int, loan: Loan, now: datetime | None = None
) -> list[list[str]]:
    """The rates of an annuity loan for a fixed period. Lists that no longer count are left out."""
    now = now or datetime.now(UTC)
    rows: list[list[str]] = []
    for lender in answer["lenders"]:
        for rate_list in lender["lists"]:
            # Never show a list after `countsUntil`: ask again instead.
            counts = datetime.fromisoformat(rate_list["countsUntil"]) >= now
            if not counts or "annuity" not in rate_list["repayments"]:
                continue
            for rate in rate_list["rates"]:
                start, end = rate["period"]["fromYears"], rate["period"]["toYears"]
                if rate["period"]["kind"] != "fixed" or start is None or end is None:
                    continue
                if not start <= years <= end or not _fits(rate["loanClass"], loan):
                    continue
                rows.append(
                    [
                        lender["name"],
                        # A condition can stand in the name, such as "only for existing homes".
                        rate_list["productName"],
                        rate_list["energyLabels"] or "",
                        f"{rate['nominalRatePercent']:.2f}",
                        rate_list["listDate"] or "",
                        rate_list["lastReadAt"],
                        # None when the lender allows no link: then name the lender only.
                        lender["sourceUrl"] or "",
                    ]
                )
    return rows


def to_csv(rows: Sequence[Sequence[str]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    writer.writerows([defuse_formula(cell) for cell in row] for row in rows)
    return out.getvalue()


def _loan(text: str) -> Loan:
    if text == "nhg":
        return "nhg"
    percent = float(text)
    if not percent > 0:
        raise ValueError(text)
    return percent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mortgage rates of Dutch lenders, as CSV.")
    parser.add_argument("--years", type=int, choices=range(1, 31), default=10, metavar="1-30")
    parser.add_argument("--loan", type=_loan, default="nhg", help="nhg, or percent of the value")
    args = parser.parse_args(argv)
    try:
        answer = get_rates(HuislyClient.from_env())
    except (HuislyApiError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    rows = to_rows(answer, args.years, args.loan)
    sys.stdout.write(to_csv(rows))
    print(
        f"{len(rows)} rates; the API has rates of {answer['lendersShown']} of "
        f"{answer['lendersKnown']} lenders. Nominal rates, not the APR (JKP), and not advice.",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
