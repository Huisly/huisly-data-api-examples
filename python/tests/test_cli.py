from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from tests.conftest import MockApi, Reply, fixture


def run(
    module: str, *args: str, base_url: str, cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ.get("PATH", ""), "HUISLY_API_KEY": "huis_live_test"}
    env["HUISLY_API_BASE_URL"] = base_url
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", f"huisly_examples.{module}", *args],
        capture_output=True,
        text=True,
        env=env,
        cwd=cwd,
        check=False,
    )


def test_address_check_prints_json(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("property")))
    result = run("address_check", "1015CC", "999", "--addition", "2", base_url=mock_api.base_url)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["check"]["bag_verblijfsobject_id"] == "0363019999999999"


def test_supply_count_prints_csv_and_credits(mock_api: MockApi) -> None:
    mock_api.replies += [
        Reply(fixture("places-search")),
        Reply(fixture("listings-page-1")),
        Reply(fixture("listings-page-2")),
    ]
    result = run("supply_count", "Amsterdam", "--type", "for-sale", base_url=mock_api.base_url)
    assert result.returncode == 0, result.stderr
    assert len(result.stdout.splitlines()) == 4
    assert "5 for-sale listings in 3 districts; 2 credits used" in result.stderr


def test_listing_search_writes_csv_and_json(mock_api: MockApi, tmp_path: Path) -> None:
    mock_api.replies += [
        Reply(fixture("places-search")),
        Reply(fixture("listings-page-1")),
        Reply(fixture("listings-page-2")),
    ]
    args = ["Amsterdam", "--type", "for-sale", "--max-price", "500000", "--pause", "0"]
    result = run("listing_search", *args, base_url=mock_api.base_url, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "5 for-sale listings in Amsterdam" in result.stderr
    assert "2 credits used" in result.stderr
    assert len((tmp_path / "listings.csv").read_text().splitlines()) == 6
    saved = json.loads((tmp_path / "listings.json").read_text())
    assert (saved["pages"], saved["moreAvailable"], len(saved["listings"])) == (2, False, 5)
    assert saved["search"]["filters"] == {"maxPriceCents": "50000000"}


def test_listing_search_says_when_more_listings_match(mock_api: MockApi, tmp_path: Path) -> None:
    mock_api.replies += [Reply(fixture("places-search")), Reply(fixture("listings-page-1"))]
    args = ["Amsterdam", "--max-pages", "1", "--out", "newest"]
    result = run("listing_search", *args, base_url=mock_api.base_url, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "More listings match: these are the newest 3" in result.stderr
    assert json.loads((tmp_path / "newest.json").read_text())["moreAvailable"] is True


def test_listing_search_rejects_a_price_range_upside_down() -> None:
    args = ["Utrecht", "--min-price", "2000", "--max-price", "1000"]
    result = run("listing_search", *args, base_url="http://127.0.0.1:9")
    assert result.returncode == 2
    assert "--min-price is above --max-price" in result.stderr


def test_place_figures_prints_csv_and_credits(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("place-insights")))
    place = "neighborhood:langestraat-e-o-jtvr6xz675kh"
    result = run("place_figures", place, base_url=mock_api.base_url)
    assert result.returncode == 0, result.stderr
    assert result.stdout.startswith("place_type,place_slug,place,cbs_code,metric,")
    assert "for 1 place; 2 credits used" in result.stderr


def test_sale_estimate_prints_json_and_the_notice(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("sale-valuation")))
    result = run("sale_estimate", "1015CC", "999", "--addition", "2", base_url=mock_api.base_url)
    assert result.returncode == 0, result.stderr
    output = json.loads(result.stdout)
    assert output["estimate"]["ranges"][0]["point_eur"] == 430000
    assert "not an appraisal (taxatie)" in output["estimate"]["notice"]
    assert "not an appraisal (taxatie)" in result.stderr


def test_missing_key_is_a_clear_error() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "huisly_examples.address_check", "1015CC", "999"],
        capture_output=True,
        text=True,
        env={"PATH": os.environ.get("PATH", "")},
        check=False,
    )
    assert result.returncode == 1
    assert "HUISLY_API_KEY" in result.stderr
