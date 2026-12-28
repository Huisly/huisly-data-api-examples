"""Search the open listings of one municipality and save them as CSV and JSON.

Filter on rent or sale, price and property type. The API returns the newest listings first, so a
run that stops at `--max-pages` still holds the newest matches.

    uv run listing-search Utrecht --type for-rent --max-price 2000 --property-type apartment

Writes `listings.csv` (one row per listing, for a spreadsheet) and `listings.json` (every field
the API sends). `--out NAME` changes the file names.

Costs: the place search is free; the listing search costs 1 credit per page of up to 50 listings.
`--max-pages` (default 5) caps what a run spends. Pages are read one at a time, with a pause
between them, and the client waits out a 429 as `Retry-After` asks.
Reference: https://docs.huisly.nl/#tag/listings/POST/data/v1/listings/search
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, get_args

from huisly_examples.client import HuislyApiError, HuislyClient
from huisly_examples.models import (
    Listing,
    ListingType,
    PlaceReference,
    PropertyType,
    SearchListingsResponse,
)
from huisly_examples.supply_count import defuse_formula, find_municipality

PAGE_SIZE = 50
COLUMNS = (
    "listed_at",
    "listing_type",
    "property_type",
    "state",
    "price_eur",
    "living_area_m2",
    "bedrooms",
    "rooms",
    "energy_label",
    "address",
    "postal_code",
    "locality",
    "district",
    "neighborhood",
    "property_slug",
    "listing_id",
    "source_url",
)


@dataclass(frozen=True)
class SearchResult:
    search: dict[str, Any]  # the request body, without the cursor
    listings: list[Listing]  # newest first, as the API sends them
    pages: int  # one credit each
    more_available: bool  # True when --max-pages stopped the run before the last page


def build_search(
    municipality: PlaceReference,
    listing_type: ListingType,
    property_types: Sequence[PropertyType] = (),
    min_price_eur: int | None = None,
    max_price_eur: int | None = None,
    *,
    descriptions: bool = False,
    only_auctions: bool = False,
    exclude_auctions: bool = False,
    exclude_short_stay: bool = False,
    offered_on: Literal["funda", "pararius"] | None = None,
    listed_within_days: int | None = None,
) -> dict[str, Any]:
    """The request body. Prices go to the API in euro cents, as strings."""
    filters: dict[str, Any] = {}
    if property_types:
        filters["propertyTypes"] = list(dict.fromkeys(property_types))
    if min_price_eur is not None:
        filters["minPriceCents"] = str(min_price_eur * 100)
    if max_price_eur is not None:
        filters["maxPriceCents"] = str(max_price_eur * 100)
    search: dict[str, Any] = {
        "listingType": listing_type,
        "places": [{"type": "municipality", "slug": municipality["slug"]}],
        "limit": PAGE_SIZE,
    }
    if descriptions:
        search["include"] = "descriptions"
    if offered_on is not None:
        search["offeredOn"] = offered_on
    if listed_within_days is not None:
        search["listedWithinDays"] = listed_within_days
    if only_auctions:
        filters["onlyAuctions"] = True
    if exclude_auctions:
        filters["excludeAuctions"] = True
    if exclude_short_stay:
        filters["excludeShortStay"] = True
    if filters:
        search["filters"] = filters
    return search


def search_listings(
    client: HuislyClient,
    search: dict[str, Any],
    max_pages: int,
    pause_seconds: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> SearchResult:
    """Follow `nextCursor` page by page, at most `max_pages` pages."""
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or max_pages < 1:
        raise ValueError("max_pages must be a whole number of at least 1")
    listings: list[Listing] = []
    cursor: str | None = None
    pages = 0
    while True:
        if pages > 0:
            sleep(pause_seconds)
        body = search if cursor is None else {**search, "cursor": cursor}
        page: SearchListingsResponse = client.post("/data/v1/listings/search", body)
        pages += 1
        listings.extend(page["data"])
        cursor = page["pagination"]["nextCursor"]
        if cursor is None or pages >= max_pages:
            return SearchResult(search, listings, pages, more_available=cursor is not None)


def euros(cents: str | None) -> str:
    """'42500000' -> '425000', '145050' -> '1450.50'. Whole-number maths, no float rounding."""
    if cents is None:
        return ""
    whole, rest = divmod(int(cents), 100)
    return str(whole) if rest == 0 else f"{whole}.{rest:02d}"


def street_address(listing: Listing) -> str:
    """'Keizersgracht 999-2', or as much of it as the listing has."""
    street = listing["location"]["publicSpace"]
    number = (listing["houseNumber"] or "") + (listing["houseLetter"] or "")
    if listing["houseNumberAddition"]:
        number += f"-{listing['houseNumberAddition']}"
    text = f"{street['displayName'] if street else ''} {number}"
    return re.sub(r"\s+", " ", text).strip()


def _name(place: PlaceReference | None) -> str:
    return place["displayName"] if place else ""


def to_csv(listings: Sequence[Listing]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for listing in listings:
        location = listing["location"]
        row = [
            listing["listedAt"],
            listing["listingType"],
            listing["propertyType"],
            listing["state"],
            euros(listing["priceCents"]),
            listing["livingAreaM2"],
            listing["bedrooms"],
            listing["rooms"],
            listing["energyLabel"],
            street_address(listing),
            _name(location["postalCode"]),
            _name(location["locality"]),
            _name(location["district"]),
            _name(location["neighborhood"]),
            listing["propertySlug"],
            listing["id"],
            listing["sources"][0]["url"] if listing["sources"] else "",
        ]
        writer.writerow(["" if v is None else defuse_formula(str(v)) for v in row])
    return out.getvalue()


def to_json(result: SearchResult, municipality: PlaceReference, searched_at: str) -> str:
    """The same document the TypeScript example writes, field for field."""
    document = {
        "searchedAt": searched_at,
        "municipality": {"slug": municipality["slug"], "displayName": municipality["displayName"]},
        "search": result.search,
        "pages": result.pages,
        "moreAvailable": result.more_available,
        "listings": result.listings,
    }
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def _credits(count: int) -> str:
    return "1 credit" if count == 1 else f"{count} credits"


def _euros_arg(text: str) -> int:
    if not text.isascii() or not text.isdigit() or len(text) > 15:
        raise argparse.ArgumentTypeError(f"expected whole euros, such as 1500, not {text!r}")
    return int(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Search the open listings of a municipality.")
    parser.add_argument("municipality")
    parser.add_argument("--type", choices=get_args(ListingType), default="for-rent")
    parser.add_argument(
        "--property-type",
        action="append",
        choices=get_args(PropertyType),
        default=[],
        help="repeat for several types",
    )
    parser.add_argument("--min-price", type=_euros_arg, help="euros (monthly rent for rentals)")
    parser.add_argument("--max-price", type=_euros_arg, help="euros (monthly rent for rentals)")
    parser.add_argument("--descriptions", action="store_true")
    parser.add_argument("--only-auctions", action="store_true")
    parser.add_argument("--exclude-auctions", action="store_true")
    parser.add_argument("--exclude-short-stay", action="store_true")
    parser.add_argument("--offered-on", choices=("funda", "pararius"))
    parser.add_argument("--listed-within-days", type=int, choices=range(1, 366), metavar="DAYS")
    parser.add_argument("--max-pages", type=int, default=5)
    parser.add_argument("--pause", type=float, default=1.0, help="seconds between pages")
    parser.add_argument("--out", default="listings", help="writes OUT.csv and OUT.json")
    args = parser.parse_args(argv)
    if args.max_pages < 1:
        parser.error("--max-pages must be at least 1")
    if not 0 <= args.pause <= 60:
        parser.error("--pause must be between 0 and 60 seconds")
    if (
        args.min_price is not None
        and args.max_price is not None
        and args.min_price > args.max_price
    ):
        parser.error("--min-price is above --max-price")
    csv_path, json_path = Path(f"{args.out}.csv"), Path(f"{args.out}.json")
    if not csv_path.parent.is_dir():
        parser.error(f"--out: no directory {csv_path.parent}")
    try:
        client = HuislyClient.from_env()
        municipality = find_municipality(client, args.municipality)
        search = build_search(
            municipality,
            args.type,
            args.property_type,
            args.min_price,
            args.max_price,
            descriptions=args.descriptions,
            only_auctions=args.only_auctions,
            exclude_auctions=args.exclude_auctions,
            exclude_short_stay=args.exclude_short_stay,
            offered_on=args.offered_on,
            listed_within_days=args.listed_within_days,
        )
        result = search_listings(client, search, args.max_pages, args.pause)
        searched_at = datetime.now(UTC).isoformat(timespec="seconds")
        json_path.write_text(to_json(result, municipality, searched_at), encoding="utf-8")
        csv_path.write_text(to_csv(result.listings), encoding="utf-8", newline="")
    except (HuislyApiError, LookupError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    print(
        f"{len(result.listings)} {args.type} listings in {municipality['displayName']} written to "
        f"{args.out}.csv and {args.out}.json; {_credits(result.pages)} used",
        file=sys.stderr,
    )
    if result.more_available:
        print(
            f"More listings match: these are the newest {len(result.listings)}. "
            "Raise --max-pages to read further.",
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
