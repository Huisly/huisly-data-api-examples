"""Count the open listings Huisly holds per wijk (CBS district) of one or more municipalities.

Writes CSV. Run it on a schedule (weekly, say) and keep the files to follow advertised supply over
time.

    uv run supply-count Utrecht Amersfoort --type for-rent --out supply.csv

Costs: the place search is free; the listing search costs 1 credit per page of up to 50 listings,
so a municipality with 1,200 open rentals costs 24 credits. `--max-pages` stops a run before it
spends more than you expect, and then writes nothing.

What the numbers are: the listings open on Huisly when the run reaches them, for the
municipalities asked. Not a count of every home on the market, and two listings of one home (two
agencies, say) count twice under `listings` and once under `properties`.
Reference: https://docs.huisly.nl/#tag/listings/POST/data/v1/listings/search
"""

from __future__ import annotations

import argparse
import csv
import io
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import get_args

from huisly_examples.client import HuislyApiError, HuislyClient
from huisly_examples.models import FoundPlace, ListingType, PlaceReference, SearchListingsResponse

PAGE_SIZE = 50
MAX_PLACES_PER_SEARCH = 10
UNKNOWN_DISTRICT = PlaceReference(slug="", displayName="(unknown)")
COLUMNS = (
    "counted_on",
    "listing_type",
    "municipality_slug",
    "municipality",
    "district_slug",
    "district",
    "listings",
    "properties",
)


class PageLimitError(Exception):
    pass


@dataclass(frozen=True)
class SupplyRow:
    listing_type: ListingType
    municipality: PlaceReference
    district: PlaceReference
    listings: int
    properties: int


@dataclass
class _Cell:
    district: PlaceReference
    ids: set[str] = field(default_factory=set)
    homes: set[str] = field(default_factory=set)


def find_municipality(client: HuislyClient, name: str) -> FoundPlace:
    """The municipality a name stands for, from the free place search. Exact names only."""
    places: list[FoundPlace] = client.get("/data/v1/places/search", {"q": name})["data"]
    wanted = name.strip().casefold()
    for place in places:
        if place["type"] == "municipality" and place["displayName"].casefold() == wanted:
            return place
    seen = ", ".join(f"{p['displayName']} ({p['type']})" for p in places) or "nothing"
    raise LookupError(f'No municipality named "{name}"; the place search found {seen}')


def count_supply(
    client: HuislyClient,
    municipalities: Sequence[PlaceReference],
    listing_type: ListingType,
    max_pages: int,
) -> tuple[list[SupplyRow], int]:
    """The rows, and the credits used (one per page)."""
    names = {place["slug"]: place for place in municipalities}
    tally: dict[str, dict[str, _Cell]] = {}
    pages = 0
    for start in range(0, len(municipalities), MAX_PLACES_PER_SEARCH):
        places = [
            {"type": "municipality", "slug": place["slug"]}
            for place in municipalities[start : start + MAX_PLACES_PER_SEARCH]
        ]
        cursor: str | None = None
        while True:
            if pages >= max_pages:
                raise PageLimitError(
                    f"Stopped at --max-pages {max_pages} ({max_pages} credits) "
                    "before the last page; nothing written"
                )
            body: dict[str, object] = {"listingType": listing_type, "places": places}
            body["limit"] = PAGE_SIZE
            if cursor is not None:
                body["cursor"] = cursor
            page: SearchListingsResponse = client.post("/data/v1/listings/search", body)
            pages += 1
            for listing in page["data"]:
                municipality = listing["location"]["municipality"]
                if municipality is None:
                    continue
                names.setdefault(municipality["slug"], municipality)
                district = listing["location"]["district"] or UNKNOWN_DISTRICT
                cells = tally.setdefault(municipality["slug"], {})
                cell = cells.setdefault(district["slug"], _Cell(district))
                cell.ids.add(listing["id"])
                cell.homes.add(listing["propertySlug"] or f"listing:{listing['id']}")
            cursor = page["pagination"]["nextCursor"]
            if cursor is None:
                break

    rows = [
        SupplyRow(listing_type, names[slug], cell.district, len(cell.ids), len(cell.homes))
        for slug, cells in tally.items()
        for cell in cells.values()
    ]
    rows.sort(key=lambda row: (row.municipality["displayName"], row.district["displayName"]))
    return rows, pages


def to_csv(rows: Sequence[SupplyRow], counted_on: str) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow(
            [
                counted_on,
                row.listing_type,
                defuse_formula(row.municipality["slug"]),
                defuse_formula(row.municipality["displayName"]),
                defuse_formula(row.district["slug"]),
                defuse_formula(row.district["displayName"]),
                row.listings,
                row.properties,
            ]
        )
    return out.getvalue()


def defuse_formula(value: str) -> str:
    """A leading quote mark keeps a spreadsheet from reading a cell as a formula.

    Looks past leading spaces, which some spreadsheets trim before they parse a cell.
    """
    first = unicodedata.normalize("NFKC", value.lstrip(" ")[:1])
    if first.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return f"'{value}"
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Count open listings per district.")
    parser.add_argument("municipalities", nargs="+", metavar="municipality")
    parser.add_argument("--type", choices=get_args(ListingType), default="for-rent")
    parser.add_argument("--max-pages", type=int, default=40)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    if args.max_pages < 1:
        parser.error("--max-pages must be at least 1")
    try:
        client = HuislyClient.from_env()
        places = [find_municipality(client, name) for name in args.municipalities]
        rows, credits_used = count_supply(client, places, args.type, args.max_pages)
    except (HuislyApiError, LookupError, OSError, PageLimitError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    text = to_csv(rows, datetime.now(UTC).date().isoformat())
    if args.out is None:
        sys.stdout.write(text)
    else:
        args.out.write_text(text, encoding="utf-8", newline="")
    total = sum(row.listings for row in rows)
    print(
        f"{total} {args.type} listings in {len(rows)} districts; {credits_used} credits used",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
