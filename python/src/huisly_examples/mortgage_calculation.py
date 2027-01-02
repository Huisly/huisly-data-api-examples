"""What a home costs a month and how much own money it takes, by this year's Dutch lending norms.

    uv run mortgage-calculation --price 425000 --rate 4.2 --income 54000 --income 38000 \\
      --own-money 40000

Leave out --price and the API picks a price from the income and own money. You choose the nominal
rate: the API fills in none. A calculation costs 1 credit. It is information, not advice: show its `notice`.
Reference: https://docs.huisly.nl/#tag/mortgages/POST/data/v1/mortgages/calculate
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from huisly_examples.client import HuislyApiError, HuislyClient
from huisly_examples.models import MortgageCalculation


@dataclass(frozen=True)
class MortgageSummary:
    status: str  # fits, short, own-money-open or income-not-judged
    rules_year: int
    price_eur: float
    loan_eur: float
    maximum_loan_eur: float | None  # the most the norms allow; None when no income was judged
    monthly_payment_eur: float  # gross, in the first month
    own_money_needed_eur: float
    own_money_short_eur: float
    notice: str


def calculate(
    client: HuislyClient,
    *,
    nominal_rate_percent: float,
    fixed_years: int = 10,
    price_euros: int | None = None,
    incomes_euros: Sequence[int] = (),
    own_money_euros: int | None = None,
) -> MortgageSummary:
    """Send whole euros, with the gross yearly income of one or two buyers."""
    body: dict[str, Any] = {"nominalRatePercent": nominal_rate_percent, "fixedYears": fixed_years}
    if price_euros is not None:
        body["priceEuros"] = price_euros
    if incomes_euros:
        body["buyers"] = [{"incomeEuros": income} for income in incomes_euros]
    if own_money_euros is not None:
        body["ownMoneyEuros"] = own_money_euros
    answer: MortgageCalculation = client.post("/data/v1/mortgages/calculate", body)
    maximum = answer["maximumLoanCents"]
    return MortgageSummary(
        status=answer["status"],
        rules_year=answer["rulesYear"],
        price_eur=_eur(answer["priceCents"]),
        loan_eur=_eur(answer["loanCents"]),
        maximum_loan_eur=None if maximum is None else _eur(maximum),
        monthly_payment_eur=_eur(answer["monthlyPaymentCents"]),
        own_money_needed_eur=_eur(answer["ownMoneyNeededCents"]),
        own_money_short_eur=_eur(answer["ownMoneyShortCents"]),
        notice=answer["notice"]["en"],
    )


def _eur(cents: str) -> float:
    """Amounts come back as euro cents in a string."""
    euros, rest = divmod(int(cents), 100)
    return euros if rest == 0 else int(cents) / 100


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A Dutch mortgage by this year's lending norms.")
    parser.add_argument("--price", type=int, help="whole euros")
    parser.add_argument("--rate", type=float, required=True, help="nominal yearly rate in percent")
    parser.add_argument("--years", type=int, default=10, help="how long the rate is fixed")
    parser.add_argument("--income", type=int, action="append", default=[], help="gross, per year")
    parser.add_argument("--own-money", type=int)
    args = parser.parse_args(argv)
    if args.price is None and not args.income:
        parser.error("give --price, --income or both")
    try:
        result = calculate(
            HuislyClient.from_env(),
            nominal_rate_percent=args.rate,
            fixed_years=args.years,
            price_euros=args.price,
            incomes_euros=args.income,
            own_money_euros=args.own_money,
        )
    except (HuislyApiError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(asdict(result), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
