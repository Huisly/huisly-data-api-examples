from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from huisly_examples.webhook import WebhookEvent
from huisly_examples.webhook_inbox import (
    MAX_ATTEMPTS,
    MAX_LOGGED_LENGTH,
    RETENTION_SECONDS,
    WebhookInbox,
    printable,
)
from tests.conftest import fixture

LISTING_ID = "0b7c7a8e-4f3e-4a51-9a39-2f1d3f5c6a10"
ID_1 = "00000000-0000-4000-8000-000000000001"
ID_2 = "00000000-0000-4000-8000-000000000002"


def event(event_id: str, timestamp: str, state: str = "available") -> WebhookEvent:
    created: dict[str, Any] = fixture("webhook-listing-created")
    listing = {**created["data"]["listing"], "state": state}
    return WebhookEvent(
        id=event_id, type=created["type"], timestamp=timestamp, data={"listing": listing}
    )


def test_keeps_an_acknowledged_event_across_a_crash(tmp_path: Path) -> None:
    path = str(tmp_path / "webhooks.sqlite")
    before = WebhookInbox(path)
    assert before.add(event(ID_1, "2026-11-15T10:00:00.000Z"))
    before.close()  # crash after the 2xx, before processing

    after = WebhookInbox(path)
    handled: list[str] = []
    assert after.drain(lambda e, _newest: handled.append(e["id"])) == 1
    assert handled == [ID_1]
    assert after.pending_count() == 0
    after.close()


def test_handles_a_repeat_once_also_after_a_restart(tmp_path: Path) -> None:
    path = str(tmp_path / "webhooks.sqlite")
    created = event(ID_1, "2026-11-15T10:00:00.000Z")
    calls: list[str] = []
    first = WebhookInbox(path)
    assert first.add(created)
    assert not first.add(created)
    first.drain(lambda e, _newest: calls.append(e["id"]))
    first.close()

    second = WebhookInbox(path)
    assert not second.add(created)
    second.drain(lambda e, _newest: calls.append(e["id"]))
    assert calls == [ID_1]
    second.close()


def test_an_older_event_never_overwrites_newer_listing_state() -> None:
    inbox = WebhookInbox(":memory:")
    inbox.add(event(ID_2, "2026-11-15T10:30:00.000Z", "sold"))
    inbox.add(event(ID_1, "2026-11-15T10:20:00.000Z", "available"))
    seen: list[tuple[str, bool]] = []
    inbox.drain(lambda e, newest: seen.append((e["timestamp"], newest)))
    assert seen == [("2026-11-15T10:30:00.000Z", True), ("2026-11-15T10:20:00.000Z", False)]
    stored = inbox.listing(LISTING_ID)
    assert stored is not None
    assert stored[1]["state"] == "sold"
    inbox.close()


def test_a_failed_handler_rolls_back_and_is_retried_up_to_a_limit(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inbox = WebhookInbox(":memory:")
    inbox.add(event(ID_1, "2026-11-15T10:00:00.000Z"))

    def failing(_event: WebhookEvent, _newest: bool) -> None:
        raise RuntimeError("downstream is down")

    for _ in range(MAX_ATTEMPTS + 2):
        assert inbox.drain(failing) == 0
    assert len(caplog.records) == MAX_ATTEMPTS
    assert inbox.listing(LISTING_ID) is None  # the state change was rolled back too
    assert inbox.pending_count() == 1  # kept, marked, for you to look at
    inbox.close()


def test_prunes_processed_ids_only_after_the_retention() -> None:
    inbox = WebhookInbox(":memory:")
    t0 = 1_794_738_068.0
    inbox.add(event(ID_1, "2026-11-15T10:00:00.000Z"), now=t0)
    inbox.drain(lambda _e, _newest: None, now=t0)
    assert inbox.prune(now=t0 + RETENTION_SECONDS - 1) == 0
    assert inbox.prune(now=t0 + RETENTION_SECONDS + 1) == 1
    inbox.close()


def test_printable_escapes_line_breaks_and_control_characters() -> None:
    forged = "evt_1\r\n2026-11-15 listing.created FAKE\x1b[31m\u2028"
    assert printable(forged) == "evt_1\\r\\n2026-11-15 listing.created FAKE\\x1b[31m\\x2028"
    assert printable("Hoofdstraat 1, Den Haag") == "Hoofdstraat 1, Den Haag"
    assert printable(None) == "None"


def test_printable_caps_the_length() -> None:
    assert len(printable("x" * 1000)) == MAX_LOGGED_LENGTH
