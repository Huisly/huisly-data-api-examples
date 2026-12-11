"""A small client for the Huisly Data API on the standard library.

It sends the `X-API-Key` header, speaks JSON, raises `HuislyApiError` with the API's error code,
and retries when the API asks for it (429 with `Retry-After`, or a 5xx). Neither is charged.
Reference: https://docs.huisly.nl/#description/errors
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from http.client import HTTPMessage
from typing import IO, Any

DEFAULT_BASE_URL = "https://api.huisly.nl"
# Name your client. The API's edge refuses urllib's default User-Agent (`Python-urllib/3.x`)
# with a 403, so a request without one never reaches the API.
USER_AGENT = "huisly-data-api-examples/0.1 (python)"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(  # noqa: PLR0917 (urllib handler signature)
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: HTTPMessage,
        newurl: str,
    ) -> None:
        return None


class HuislyApiError(Exception):
    """An error response, `{"error": {"code", "message", "details"?}}`. Branch on `code`."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        details: Any = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status = status
        self.code = code
        self.details = details
        # The `X-Request-Id` header. Quote it to Huisly support.
        self.request_id = request_id


def api_key_from_env(env: Mapping[str, str] = os.environ) -> str:
    """The API key from `HUISLY_API_KEY`. Keep keys on servers; never ship one to a browser."""
    key = env.get("HUISLY_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "Set HUISLY_API_KEY to your API key (create one at https://www.huisly.nl/business)."
        )
    return key


class HuislyClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = DEFAULT_BASE_URL,
        *,
        max_retries: int = 2,
        max_wait_seconds: float = 30,
        timeout_seconds: float = 30,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._max_wait_seconds = max_wait_seconds
        self._timeout_seconds = timeout_seconds
        self._sleep = sleep
        self._opener = urllib.request.build_opener(_NoRedirect())

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> HuislyClient:
        """A client from `HUISLY_API_KEY`, and `HUISLY_API_BASE_URL` when set."""
        base_url = env.get("HUISLY_API_BASE_URL", "").strip() or DEFAULT_BASE_URL
        return cls(api_key_from_env(env), base_url)

    def get(self, path: str, query: Mapping[str, str | None] | None = None) -> Any:
        params = {name: value for name, value in (query or {}).items() if value is not None}
        url = f"{self._base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return self._request("GET", url, None)

    def post(self, path: str, body: Any) -> Any:
        return self._request("POST", f"{self._base_url}{path}", json.dumps(body).encode())

    def _request(self, method: str, url: str, body: bytes | None) -> Any:
        headers = {
            "X-API-Key": self._api_key,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        attempt = 0
        while True:
            request = urllib.request.Request(url, data=body, method=method, headers=headers)  # noqa: S310
            try:
                with self._opener.open(request, timeout=self._timeout_seconds) as response:
                    return json.load(response)
            except urllib.error.HTTPError as response:
                error = _to_error(response)
                retryable = response.code == 429 or response.code >= 500
                if not retryable or attempt >= self._max_retries:
                    raise error from None
                seconds = retry_after_seconds(response.headers.get("Retry-After"))
                wait = seconds if seconds is not None else 2**attempt
                if wait > self._max_wait_seconds:
                    raise error from None
                self._sleep(wait)
                attempt += 1


def retry_after_seconds(header: str | None) -> int | None:
    """`Retry-After` in seconds, or None. The API sends whole seconds."""
    if header is None or not header.isascii() or not header.strip().isdigit():
        return None
    return int(header)


def _to_error(response: urllib.error.HTTPError) -> HuislyApiError:
    request_id = response.headers.get("X-Request-Id")
    text = response.read().decode(errors="replace")
    try:
        error = json.loads(text).get("error", {})
        code = error.get("code")
        if isinstance(code, str):
            return HuislyApiError(
                response.code, code, str(error.get("message", "")), error.get("details"), request_id
            )
    except (ValueError, AttributeError):
        pass  # Not the API's JSON: a proxy or load balancer answered.
    return HuislyApiError(response.code, "unexpected_response", text[:200], None, request_id)
