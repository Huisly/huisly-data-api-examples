from __future__ import annotations

import pytest

from huisly_examples.client import HuislyApiError, api_key_from_env
from tests.conftest import MockApi, Reply, fixture


def test_sends_the_api_key_and_returns_the_body(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("places-search")))
    result = mock_api.client().get("/data/v1/places/search", {"q": "Amsterdam", "skip": None})
    assert len(result["data"]) == 3
    assert mock_api.requests[0].headers["x-api-key"] == "huis_live_test"
    # urllib's default User-Agent is refused at the API's edge (403, Cloudflare 1010).
    assert mock_api.requests[0].headers["user-agent"].startswith("huisly-data-api-examples/")
    assert mock_api.requests[0].query == {"q": "Amsterdam"}


def test_waits_for_retry_after_then_retries(mock_api: MockApi) -> None:
    mock_api.replies += [
        Reply(fixture("error-rate-limited"), 429, {"Retry-After": "7"}),
        Reply(fixture("places-search")),
    ]
    waits: list[float] = []
    mock_api.client(sleep=waits.append).get("/data/v1/places/search", {"q": "x"})
    assert waits == [7]
    assert len(mock_api.requests) == 2


def test_gives_up_after_max_retries(mock_api: MockApi) -> None:
    mock_api.replies += [Reply(fixture("error-server"), 500), Reply(fixture("error-server"), 500)]
    with pytest.raises(HuislyApiError) as raised:
        mock_api.client(max_retries=1).get("/data/v1/balance")
    assert raised.value.code == "internal_error"
    assert len(mock_api.requests) == 2


def test_stops_when_retry_after_exceeds_the_wait_budget(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply(fixture("error-rate-limited"), 429, {"Retry-After": "60"}))
    waits: list[float] = []
    with pytest.raises(HuislyApiError) as raised:
        mock_api.client(sleep=waits.append).get("/data/v1/balance")
    assert (raised.value.status, raised.value.code) == (429, "rate_limited")
    assert waits == []
    assert len(mock_api.requests) == 1


def test_does_not_follow_redirects(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply("", 302, {"Location": "/elsewhere"}))
    with pytest.raises(HuislyApiError) as raised:
        mock_api.client().get("/data/v1/balance")
    assert raised.value.status == 302
    assert len(mock_api.requests) == 1


def test_does_not_retry_a_402(mock_api: MockApi) -> None:
    mock_api.replies.append(
        Reply(fixture("error-insufficient-credits"), 402, {"X-Request-Id": "req_1"})
    )
    with pytest.raises(HuislyApiError) as raised:
        mock_api.client().post("/data/v1/listings/search", {})
    assert (raised.value.status, raised.value.code, raised.value.request_id) == (
        402,
        "insufficient_credits",
        "req_1",
    )
    assert len(mock_api.requests) == 1


def test_reports_a_body_that_is_not_the_api_error_shape(mock_api: MockApi) -> None:
    mock_api.replies.append(Reply("<html>Bad gateway</html>", 502))
    with pytest.raises(HuislyApiError) as raised:
        mock_api.client(max_retries=0).get("/data/v1/balance")
    assert (raised.value.status, raised.value.code) == (502, "unexpected_response")


def test_reads_the_key_from_the_environment() -> None:
    assert api_key_from_env({"HUISLY_API_KEY": " huis_live_x "}) == "huis_live_x"
    with pytest.raises(RuntimeError, match="HUISLY_API_KEY"):
        api_key_from_env({})
