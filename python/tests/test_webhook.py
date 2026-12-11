from __future__ import annotations

import json

import pytest

from huisly_examples.webhook import WebhookVerificationError, sign, verify_webhook
from tests.conftest import fixture

SECRET = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"
BODY = json.dumps(fixture("webhook-listing-created")).encode()
ID = "3f6d8a52-91c4-4b0e-8f1a-5d2c7e9b4a10"
TIMESTAMP = "1794738068"
NOW = float(TIMESTAMP)


def headers(signature: str | None = None) -> dict[str, str]:
    return {
        "webhook-id": ID,
        "webhook-timestamp": TIMESTAMP,
        "webhook-signature": signature or sign(SECRET, ID, TIMESTAMP, BODY),
    }


def test_matches_the_standard_webhooks_test_vector() -> None:
    signature = sign(SECRET, "msg_p5jXN8AQM9LWM0D4loKWxJek", "1614265330", b'{"test": 2432232314}')
    assert signature == "v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE="


def test_accepts_a_signed_request() -> None:
    assert verify_webhook(SECRET, headers(), BODY, NOW)["type"] == "listing.created"


@pytest.mark.parametrize("suffix", ["", "?"])
def test_rejects_an_empty_or_malformed_signing_key(suffix: str) -> None:
    with pytest.raises(ValueError, match="non-empty base64"):
        verify_webhook(f"whsec_{suffix}", headers(), BODY, NOW)


def test_accepts_the_second_signature_during_rotation() -> None:
    old = sign("whsec_dGhlIG9sZCBzZWNyZXQgb2YgdGhpcyBlbmRwb2ludA==", ID, TIMESTAMP, BODY)
    both = f"{old} {sign(SECRET, ID, TIMESTAMP, BODY)}"
    assert verify_webhook(SECRET, headers(both), BODY, NOW)["id"] == ID


@pytest.mark.parametrize(
    ("hdrs", "body"),
    [
        pytest.param(headers(), BODY.replace(b"42500000", b"1"), id="changed body"),
        pytest.param(headers(sign("whsec_b3RoZXI=", ID, TIMESTAMP, BODY)), BODY, id="other secret"),
        pytest.param(
            headers(sign(SECRET, ID, TIMESTAMP, BODY).replace("v1,", "v2,")), BODY, id="v2"
        ),
        pytest.param({"webhook-id": ID, "webhook-timestamp": TIMESTAMP}, BODY, id="no signature"),
    ],
)
def test_rejects_tampering(hdrs: dict[str, str], body: bytes) -> None:
    with pytest.raises(WebhookVerificationError):
        verify_webhook(SECRET, hdrs, body, NOW)


@pytest.mark.parametrize("offset", [-301, 301])
def test_rejects_a_timestamp_more_than_5_minutes_off(offset: int) -> None:
    with pytest.raises(WebhookVerificationError, match="5 minutes"):
        verify_webhook(SECRET, headers(), BODY, NOW + offset)


def test_accepts_a_timestamp_exactly_5_minutes_off() -> None:
    verify_webhook(SECRET, headers(), BODY, NOW + 300)


def test_rejects_a_body_whose_id_is_not_the_webhook_id() -> None:
    other = BODY.replace(ID.encode(), b"00000000-0000-4000-8000-000000000000")
    with pytest.raises(WebhookVerificationError, match="does not match"):
        verify_webhook(SECRET, headers(sign(SECRET, ID, TIMESTAMP, other)), other, NOW)


def test_rejects_signed_json_missing_event_fields() -> None:
    incomplete = json.dumps({"id": ID}).encode()
    with pytest.raises(WebhookVerificationError, match="missing webhook event fields"):
        verify_webhook(SECRET, headers(sign(SECRET, ID, TIMESTAMP, incomplete)), incomplete, NOW)
