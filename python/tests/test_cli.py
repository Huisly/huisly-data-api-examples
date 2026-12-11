from __future__ import annotations

import json
import os
import subprocess
import sys

from tests.conftest import MockApi, Reply, fixture


def run(module: str, *args: str, base_url: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": os.environ.get("PATH", ""), "HUISLY_API_KEY": "huis_live_test"}
    env["HUISLY_API_BASE_URL"] = base_url
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", f"huisly_examples.{module}", *args],
        capture_output=True,
        text=True,
        env=env,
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
