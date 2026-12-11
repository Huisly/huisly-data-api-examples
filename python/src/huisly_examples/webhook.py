"""Verify a Huisly webhook request.

Huisly signs as Standard Webhooks (https://www.standardwebhooks.com): `webhook-signature` holds
one or more `v1,<base64>` signatures, separated by spaces, each the HMAC-SHA256 of
`<webhook-id>.<webhook-timestamp>.<raw body>` keyed with the bytes of the base64 after `whsec_`.
For 24 hours after a secret is rotated, the header carries two signatures.
Reference: https://docs.huisly.nl/#description/webhooks
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import time
from typing import Any, Protocol, TypedDict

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
    if not secret.startswith(SECRET_PREFIX):
        raise ValueError(f'A webhook secret starts with "{SECRET_PREFIX}"')
    return base64.b64decode(secret.removeprefix(SECRET_PREFIX))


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
    if not timestamp.isdigit() or abs(current - int(timestamp)) > TOLERANCE_SECONDS:
        raise WebhookVerificationError("Timestamp is not within 5 minutes of now")

    expected = sign(secret, webhook_id, timestamp, raw_body).encode()
    if not any(
        candidate.startswith("v1,") and hmac.compare_digest(candidate.encode(), expected)
        for candidate in signatures.split(" ")
    ):
        raise WebhookVerificationError("No signature matches")

    try:
        event: WebhookEvent = json.loads(raw_body)
    except (ValueError, binascii.Error) as error:
        raise WebhookVerificationError("Body is not JSON") from error
    if event.get("id") != webhook_id:
        raise WebhookVerificationError("Body id does not match webhook-id")
    return event
