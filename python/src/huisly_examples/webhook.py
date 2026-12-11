"""Verify a Huisly webhook request.

Huisly signs as Standard Webhooks (https://www.standardwebhooks.com): `webhook-signature` holds
one or more `v1,<base64>` signatures, separated by spaces, each the HMAC-SHA256 of
`<webhook-id>.<webhook-timestamp>.<raw body>` keyed with the bytes of the base64 after `whsec_`.
For 24 hours after a secret is rotated, the header carries two signatures.
Reference: https://docs.huisly.nl/#description/webhooks
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import datetime
from typing import Any, Protocol, TypedDict, cast

SECRET_PREFIX = "whsec_"  # noqa: S105 (a prefix, not a secret)
TOLERANCE_SECONDS = 5 * 60


class Headers(Protocol):
    """Case-insensitive header lookup: `http.server`'s `self.headers`, or most frameworks'."""

    def get(self, name: str, /) -> str | None: ...


class WebhookVerificationError(Exception):
    pass


class WebhookEvent(TypedDict):
    id: str
    type: str
    timestamp: str  # when the change happened (RFC 3339), not the delivery time
    data: dict[str, Any]


def secret_key(secret: str) -> bytes:
    error_message = f'A webhook secret must be "{SECRET_PREFIX}" followed by non-empty base64'
    if not secret.startswith(SECRET_PREFIX):
        raise ValueError(error_message)
    encoded = secret.removeprefix(SECRET_PREFIX)
    try:
        key = base64.b64decode(encoded, validate=True)
    except ValueError:
        raise ValueError(error_message) from None
    if not key or base64.b64encode(key).decode() != encoded:
        raise ValueError(error_message)
    return key


def sign(secret: str, webhook_id: str, timestamp: str, raw_body: bytes) -> str:
    """`v1,<base64>` for this id, timestamp and body. Public for tests and local senders."""
    signed = f"{webhook_id}.{timestamp}.".encode() + raw_body
    digest = hmac.new(secret_key(secret), signed, hashlib.sha256).digest()
    return "v1," + base64.b64encode(digest).decode()


def verify_webhook(
    secret: str,
    headers: Headers,
    raw_body: bytes,
    now: float | None = None,
) -> WebhookEvent:
    """The event, once the signature and timestamp check out.

    Pass the body exactly as received: parsing and re-serializing JSON breaks the signature.
    """
    webhook_id = headers.get("webhook-id")
    timestamp = headers.get("webhook-timestamp")
    signatures = headers.get("webhook-signature")
    if not webhook_id or not timestamp or not signatures:
        raise WebhookVerificationError("Missing webhook-id, webhook-timestamp or webhook-signature")
    current = time.time() if now is None else now
    if not timestamp.isascii() or not timestamp.isdigit():
        raise WebhookVerificationError("Timestamp must be ASCII digits")
    if abs(current - float(timestamp)) > TOLERANCE_SECONDS:
        raise WebhookVerificationError("Timestamp is not within 5 minutes of now")

    expected = sign(secret, webhook_id, timestamp, raw_body).encode()
    if not any(
        candidate.startswith("v1,") and hmac.compare_digest(candidate.encode(), expected)
        for candidate in signatures.split(" ")
    ):
        raise WebhookVerificationError("No signature matches")

    try:
        event = json.loads(raw_body)
    except ValueError:
        raise WebhookVerificationError("Body is not JSON") from None
    if not isinstance(event, dict) or event.get("id") != webhook_id:
        raise WebhookVerificationError("Body id does not match webhook-id")
    event_type = event.get("type")
    event_at = event.get("timestamp")
    data = event.get("data")
    if (
        not isinstance(event_type, str)
        or not isinstance(event_at, str)
        or not isinstance(data, dict)
    ):
        raise WebhookVerificationError("Body is missing webhook event fields")
    try:
        at = datetime.fromisoformat(event_at)
    except ValueError:
        raise WebhookVerificationError("Body timestamp is invalid") from None
    if at.tzinfo is None:
        raise WebhookVerificationError("Body timestamp must include a time zone")
    return cast(WebhookEvent, event)
