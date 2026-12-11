"""Check a Dutch address for an intake form.

Postal code and house number in; the BAG ids, the newest WOZ value and the registered energy
label out.

    uv run address-check 1015CC 999 --addition 2

One property lookup costs 2 credits. An unknown or ambiguous address is free (400 and 409 are not
charged), and the 409 lists the letters and additions to choose from.
Reference: https://docs.huisly.nl/#tag/properties/GET/data/v1/properties/lookup
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from typing import Literal

from huisly_examples.client import HuislyApiError, HuislyClient
from huisly_examples.models import AmbiguousAddressCandidate, Property

_POSTAL_CODE = re.compile(r"[1-9][0-9]{3}[A-Z]{2}")
_HOUSE_NUMBER = re.compile(r"[1-9][0-9]{0,4}")


@dataclass(frozen=True)
class Woz:
    value: int
    reference_date: str


@dataclass(frozen=True)
class EnergyLabel:
    energy_class: str
    registered_on: str
    valid_until: str
    source: str  # show this with the label: EP-Online's terms ask for it


@dataclass(frozen=True)
class AddressCheck:
    property_slug: str
    address: str
    bag_verblijfsobject_id: str | None
    bag_nummeraanduiding_id: str | None
    woz: Woz | None
    energy_label: EnergyLabel | None


@dataclass(frozen=True)
class Found:
    check: AddressCheck
    status: Literal["found"] = "found"


@dataclass(frozen=True)
class Ambiguous:
    candidates: list[AmbiguousAddressCandidate]
    status: Literal["ambiguous"] = "ambiguous"


@dataclass(frozen=True)
class UnknownAddress:
    status: Literal["unknown_address"] = "unknown_address"


AddressCheckResult = Found | Ambiguous | UnknownAddress


def normalize_postal_code(text: str) -> str:
    """'1015 cc' -> '1015CC'. Raises ValueError on anything that cannot be a Dutch postal code."""
    postal_code = re.sub(r"\s+", "", text).upper()
    if not _POSTAL_CODE.fullmatch(postal_code):
        raise ValueError(f'Not a Dutch postal code: "{text}" (expected e.g. 1015 CC)')
    return postal_code


def check_address(
    client: HuislyClient,
    postal_code: str,
    house_number: str,
    house_letter: str | None = None,
    house_number_addition: str | None = None,
) -> AddressCheckResult:
    number = house_number.strip()
    if not _HOUSE_NUMBER.fullmatch(number):
        raise ValueError(f'Not a house number: "{house_number}"')
    try:
        found: Property = client.get(
            "/data/v1/properties/lookup",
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
        raise
    return Found(check=summarize(found))


def summarize(found: Property) -> AddressCheck:
    newest = max(found["wozValues"], key=lambda woz: woz["referenceDate"], default=None)
    label = found["registeredEnergyLabel"]
    return AddressCheck(
        property_slug=found["slug"],
        address=format_address(found),
        bag_verblijfsobject_id=found["bagVerblijfsobjectId"],
        bag_nummeraanduiding_id=found["bagNummeraanduidingId"],
        woz=Woz(newest["value"], newest["referenceDate"]) if newest else None,
        energy_label=EnergyLabel(
            energy_class=label["energyClass"].upper(),
            registered_on=label["registeredOn"],
            valid_until=label["validUntil"],
            source=label["attribution"]["publisher"],
        )
        if label
        else None,
    )


def format_address(found: Property) -> str:
    """'Keizersgracht 999-2, 1015CC Amsterdam', from the parts the API returns."""
    location = found["location"]
    street = location["publicSpace"]["displayName"] if location["publicSpace"] else ""
    addition = found["houseNumberAddition"]
    number = (found["houseNumber"] or "") + (found["houseLetter"] or "")
    number += f"-{addition}" if addition else ""
    town = location["locality"]["displayName"] if location["locality"] else ""
    text = f"{street} {number}, {found['postalCode'] or ''} {town}"
    return re.sub(r"\s+", " ", text).strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a Dutch address with the Huisly Data API.")
    parser.add_argument("postal_code")
    parser.add_argument("house_number")
    parser.add_argument("--letter")
    parser.add_argument("--addition")
    args = parser.parse_args(argv)
    try:
        result = check_address(
            HuislyClient.from_env(), args.postal_code, args.house_number, args.letter, args.addition
        )
    except (HuislyApiError, OSError, RuntimeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(asdict(result), indent=2, ensure_ascii=False))
    return 0 if isinstance(result, Found) else 1


if __name__ == "__main__":
    sys.exit(main())
