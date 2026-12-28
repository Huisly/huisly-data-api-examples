"""One page of developments with homes for sale in Amsterdam. Each run costs one credit."""

import argparse
import json
import sys
from typing import Any, cast

from huisly_examples.client import HuislyApiError, HuislyClient


def projects(client: HuislyClient, cursor: str | None = None) -> dict[str, Any]:
    query = {
        "placeType": "municipality",
        "placeSlug": "amsterdam-gsxxzjaz98rj",
        "listingType": "for-sale",
        "limit": "20",
        "cursor": cursor,
    }
    return cast(dict[str, Any], client.get("/data/v1/new-build-projects", query))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cursor", nargs="?", help="pagination.nextCursor from the previous page")
    args = parser.parse_args()
    try:
        page = projects(HuislyClient.from_env(), args.cursor)
    except (RuntimeError, HuislyApiError) as error:
        print(error, file=sys.stderr)
        return 1
    print(json.dumps(page, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
