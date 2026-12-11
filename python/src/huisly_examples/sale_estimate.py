"""A sale-price estimate for a Dutch home, from its postal code and house number.

This is a model estimate, not an appraisal (taxatie): an indicative range a statistical model
computes from public data (WOZ values, published sales, asking prices nearby). Nobody visited the
home. Do not present it as a valuation report, and do not use it where a lender, a court or the
tax office asks for a taxatie by a registered appraiser.

    uv run sale-estimate 1015CC 999 --addition 2

An estimate costs 3 credits (beta). An unknown or ambiguous address, and a home the model cannot
value, are free; the answer says which.
Reference: https://docs.huisly.nl/#tag/valuations/GET/data/v1/valuations/lookup
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from typing import Literal

from huisly_examples.address_check import format_address, normalize_postal_code
from huisly_examples.client import HuislyApiError, HuislyClient
from huisly_examples.models import AmbiguousAddressCandidate, SaleValuation

NOTICE = (
    "Model estimate, not an appraisal (taxatie): an indicative range computed from public data, "
    "without a visit to the home. Not a valuation report."
)
GROUND_LEASE_NOTES = {
    "own_land": None,
    "assumed_bought_off": "Assumes any ground lease (erfpacht) is bought off.",
    "ongoing": "The home has a ground lease (erfpacht) that is not bought off; "
    "the range assumes it is, and the canon is not deducted.",
}
_HOUSE_NUMBER = re.compile(r"[1-9][0-9]{0,4}")


@dataclass(frozen=True)
class Range:
    basis: str  # the area assumed: registered_area (BAG), advertised_area or completed_unit
    area_m2: float
    low_eur: int
    high_eur: int
    point_eur: int  # the model's central estimate, inside the range
    likely_low_eur: int | None  # a narrower range, aimed at half of the tested sales
    likely_high_eur: int | None


@dataclass(frozen=True)
class Estimate:
    address: str
    as_of: str
    method: str
    ranges: list[Range]
    asking_price_eur: int | None
    asking_price_vs_range: str | None  # below, within, above or conditional
    ground_lease: str
    ground_lease_note: str | None
    tested_sales: int  # recent sales held out from fitting the model
    share_of_tested_sales_in_range: float  # compare with target_share
    target_share: float
    share_of_tested_sales_in_likely_range: float | None  # aimed at 0.5
    homes_for_sale_nearby: int
    sources: list[str]
    notice: str = NOTICE


@dataclass(frozen=True)
class Found:
    estimate: Estimate
    status: Literal["estimate"] = "estimate"


@dataclass(frozen=True)
class Ambiguous:
    candidates: list[AmbiguousAddressCandidate]
    status: Literal["ambiguous"] = "ambiguous"


@dataclass(frozen=True)
class UnknownAddress:
    status: Literal["unknown_address"] = "unknown_address"


@dataclass(frozen=True)
class Unavailable:
    """The model has no estimate for this home, for example one outside its coverage."""

    status: Literal["valuation_unavailable"] = "valuation_unavailable"


SaleEstimateResult = Found | Ambiguous | UnknownAddress | Unavailable


def estimate_sale(
    client: HuislyClient,
    postal_code: str,
    house_number: str,
    house_letter: str | None = None,
    house_number_addition: str | None = None,
) -> SaleEstimateResult:
    number = house_number.strip()
    if not _HOUSE_NUMBER.fullmatch(number):
        raise ValueError(f'Not a house number: "{house_number}"')
    try:
        valuation: SaleValuation = client.get(
            "/data/v1/valuations/lookup",
            {
                "postalCode": normalize_postal_code(postal_code),
                "houseNumber": number,
                "houseLetter": (house_letter or "").strip() or None,
                "houseNumberAddition": (house_number_addition or "").strip() or None,
            },
        )
    except HuislyApiError as error:
        if error.code == "ambiguous_address":
            return Ambiguous(candidates=error.details["candidates"])
        if error.code == "unknown_address":
            return UnknownAddress()
        if error.code == "valuation_unavailable":
            return Unavailable()
        raise
    return Found(estimate=summarize(valuation))


def _eur(cents: str) -> int:
    """Euro cents as a string -> whole euros, rounded half up."""
    return (int(cents) + 50) // 100


def _eur_or_none(cents: str | None) -> int | None:
    return None if cents is None else _eur(cents)


def summarize(valuation: SaleValuation) -> Estimate:
    home = valuation["property"]
    evidence = valuation["evidence"]
    return Estimate(
        address=format_address(home) if home else "",
        as_of=valuation["asOf"],
        method=valuation["method"],
        ranges=[
            Range(
                basis=s["basis"],
                area_m2=s["areaM2"],
                low_eur=_eur(s["lowCents"]),
                high_eur=_eur(s["highCents"]),
                point_eur=_eur(s["pointCents"]),
                likely_low_eur=_eur_or_none(s["likelyLowCents"]),
                likely_high_eur=_eur_or_none(s["likelyHighCents"]),
            )
            for s in valuation["scenarios"]
        ],
        asking_price_eur=_eur_or_none(valuation["askingPriceCents"]),
        asking_price_vs_range=valuation["badge"],
        ground_lease=valuation["groundLease"],
        ground_lease_note=GROUND_LEASE_NOTES.get(
            valuation["groundLease"], f"Ground lease: {valuation['groundLease']}"
        ),
        tested_sales=evidence["testedSales"],
        share_of_tested_sales_in_range=evidence["coverage"],
        target_share=evidence["targetCoverage"],
        share_of_tested_sales_in_likely_range=evidence["likelyCoverage"],
        homes_for_sale_nearby=valuation["comparables"]["total"],
        sources=[f"{s['label']} ({s['license']})" for s in valuation["sources"]],
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="A model estimate of a Dutch home's sale price. Not an appraisal (taxatie)."
    )
    parser.add_argument("postal_code")
    parser.add_argument("house_number")
    parser.add_argument("--letter")
    parser.add_argument("--addition")
    args = parser.parse_args(argv)
    try:
        result = estimate_sale(
            HuislyClient.from_env(), args.postal_code, args.house_number, args.letter, args.addition
        )
    except (HuislyApiError, OSError, RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(asdict(result), indent=2, ensure_ascii=False))
    if isinstance(result, Found):
        print(NOTICE, file=sys.stderr)
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
