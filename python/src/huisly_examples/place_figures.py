"""Neighbourhood figures as CSV: people, homes, WOZ, energy labels, liveability and crime.

For research, policy work and investment screening: one row per place per figure, with the same
figure for the district, municipality and the Netherlands beside it.

    uv run place-figures "Langestraat e.o." Jordaan --out figures.csv

Name a municipality, district (wijk) or neighbourhood (buurt). When a name fits several places,
the error lists them as `type:slug`; pass that instead of the name.

Costs: the place search is free; the figures cost 2 credits per place.
Credit the sources when you republish the figures: each row's `source` column names them.
Reference: https://docs.huisly.nl/#tag/places/GET/data/v1/places/insights
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import get_args

from huisly_examples.client import HuislyApiError, HuislyClient
from huisly_examples.models import (
    FoundPlace,
    PlaceAttribution,
    PlaceInsights,
    PlaceInsightsPlaceType,
)
from huisly_examples.supply_count import defuse_formula

FIGURE_TYPES: tuple[str, ...] = get_args(PlaceInsightsPlaceType)
_NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?")
_SELECTOR = re.compile(r"(municipality|district|neighborhood):([a-z0-9][a-z0-9-]{0,199})")
COLUMNS = (
    "place_type",
    "place_slug",
    "place",
    "cbs_code",
    "metric",
    "unit",
    "period_start",
    "period_end",
    "value",
    "district_value",
    "municipality_value",
    "country_value",
    "status",
    "source",
)


def find_place(client: HuislyClient, name: str, place_type: str | None = None) -> tuple[str, str]:
    """`(type, slug)` for a name, or for a `type:slug` the caller already has."""
    selector = _SELECTOR.fullmatch(name.strip())
    if selector:
        if place_type is not None and selector[1] != place_type:
            raise LookupError(f"{name} is a {selector[1]}, not a {place_type}")
        return selector[1], selector[2]
    places: list[FoundPlace] = client.get("/data/v1/places/search", {"q": name})["data"]
    wanted = name.strip().casefold()
    matches = [
        p
        for p in places
        if p["type"] in FIGURE_TYPES
        and (place_type is None or p["type"] == place_type)
        and p["displayName"].casefold() == wanted
    ]
    if len(matches) == 1:
        return matches[0]["type"], matches[0]["slug"]
    if matches:
        options = ", ".join(f"{_describe(p)} = {p['type']}:{p['slug']}" for p in matches)
        raise LookupError(f'Several places are named "{name}": {options}. Pass one type:slug')
    seen = ", ".join(_describe(p) for p in places) or "nothing"
    raise LookupError(f'No municipality, district or neighbourhood named "{name}"; found {seen}')


def _describe(place: FoundPlace) -> str:
    parent = place["parent"]
    where = f" in {parent['displayName']}" if parent else ""
    return f"{place['displayName']} ({place['type']}{where})"


def get_figures(client: HuislyClient, place_type: str, slug: str) -> PlaceInsights:
    figures: PlaceInsights = client.get(
        "/data/v1/places/insights", {"type": place_type, "slug": slug}
    )
    return figures


def credit(attribution: Sequence[PlaceAttribution]) -> str:
    """'Centraal Bureau voor de Statistiek (CBS), CC-BY-4.0 (https://...); ...': the credit."""
    return "; ".join(f"{a['publisher']}, {a['license']} ({a['licenseUrl']})" for a in attribution)


def to_rows(figures: PlaceInsights) -> list[list[str]]:
    """Every figure, then the liveability score, then the newest year of registered crime."""
    place = [figures["type"], figures["slug"], figures["displayName"], figures["cbsCode"]]
    source = credit(figures["attribution"])
    rows: list[list[str]] = []
    for metric in sorted(figures["metrics"], key=lambda m: m["key"]):
        latest = metric["latest"]
        around = {c["place"]: _number(c["value"]) for c in metric["comparisons"]}
        rows.append(
            [
                *place,
                metric["key"],
                metric["unit"],
                latest["period"]["start"],
                latest["period"]["end"],
                _number(latest["value"]),
                around.get("district", ""),
                around.get("municipality", ""),
                around.get("country", ""),
                "",
                source,
            ]
        )
    liveability = figures["liveability"]
    if liveability is not None:
        year = liveability["measurementYear"]
        rows.append(
            [
                *place,
                "liveability.score",
                "score",
                f"{year}-01-01",
                f"{year}-12-31",
                _number(liveability["score"]),
                "",
                "",
                "",
                "",
                source,
            ]
        )
    crime = figures["crime"]
    if crime is not None and crime["years"]:
        newest = max(crime["years"], key=lambda y: y["year"])
        status = "" if newest["status"] == "final" else "provisional"
        for category in sorted(newest["categories"], key=lambda c: c["code"]):
            rows.append(
                [
                    *place,
                    f"crime.{category['name']}",
                    "count",
                    f"{newest['year']}-01-01",
                    f"{newest['year']}-12-31",
                    str(category["count"]),
                    "",
                    "",
                    "",
                    status,
                    credit([crime["attribution"]]),
                ]
            )
    return rows


def _number(value: float) -> str:
    """1180 -> '1180', 82.4 -> '82.4': the figure as the API sends it."""
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _places(count: int) -> str:
    return "1 place" if count == 1 else f"{count} places"


def to_csv(rows: Sequence[Sequence[str]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    # Numbers stay numbers (a figure can be negative); every other cell is defused.
    writer.writerows(
        [cell if _NUMBER.fullmatch(cell) else defuse_formula(cell) for cell in row] for row in rows
    )
    return out.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Figures about a Dutch place, as CSV.")
    parser.add_argument("places", nargs="+", metavar="place", help="a name, or type:slug")
    parser.add_argument("--type", choices=FIGURE_TYPES, help="only places of this type")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        client = HuislyClient.from_env()
        selected = list(dict.fromkeys(find_place(client, name, args.type) for name in args.places))
        rows = [row for t, slug in selected for row in to_rows(get_figures(client, t, slug))]
        text = to_csv(rows)
        if args.out is None:
            sys.stdout.write(text)
        else:
            args.out.write_text(text, encoding="utf-8", newline="")
    except (HuislyApiError, LookupError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    print(
        f"{len(rows)} figures for {_places(len(selected))}; {2 * len(selected)} credits used",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
