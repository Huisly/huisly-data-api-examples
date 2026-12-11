from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from typing import Any

import pytest

from huisly_examples.webhook import WebhookEvent, sign
from huisly_examples.webhook_inbox import WebhookInbox
from huisly_examples.webhook_receiver import WebhookServer
from tests.conftest import fixture

SECRET = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw"


class Receiver:
    def __init__(self, inbox: WebhookInbox | None = None) -> None:
        self.handled: list[WebhookEvent] = []
        self.inbox = inbox or WebhookInbox(":memory:")
        self.server = WebhookServer(
            ("127.0.0.1", 0), SECRET, self.inbox, self._handle, worker=False
        )
        self.url = f"http://127.0.0.1:{self.server.server_port}/"

    def deliver(self, event: dict[str, Any], signature: str | None = None) -> int:
        body = json.dumps(event).encode()
        timestamp = str(int(time.time()))
        request = urllib.request.Request(  # noqa: S310
            self.url,
            data=body,
            method="POST",
            headers={
                "content-type": "application/json",
                "webhook-id": event["id"],
                "webhook-timestamp": timestamp,
                "webhook-signature": signature or sign(SECRET, event["id"], timestamp, body),
            },
        )
        try:
            with urllib.request.urlopen(request) as response:  # noqa: S310
                status: int = response.status
        except urllib.error.HTTPError as error:
            status = error.code
        if status == 204:
            self.server.process_pending()  # what the worker thread does after each delivery
        return status

    def _handle(self, event: WebhookEvent, newest: bool) -> None:
        if newest:
            self.handled.append(event)


@pytest.fixture
def receiver() -> Iterator[Receiver]:
    r = Receiver()
    threading.Thread(target=r.server.serve_forever, args=(0.01,), daemon=True).start()
    yield r
    r.server.shutdown()
    r.server.server_close()


def event(event_id: str, timestamp: str) -> dict[str, Any]:
    return {**fixture("webhook-listing-created"), "id": event_id, "timestamp": timestamp}


def test_acknowledges_and_handles_a_repeat_once(receiver: Receiver) -> None:
    created = fixture("webhook-listing-created")
    assert receiver.deliver(created) == 204
    assert receiver.deliver(created) == 204
    assert len(receiver.handled) == 1


def test_refuses_a_bad_signature(receiver: Receiver) -> None:
    assert receiver.deliver(fixture("webhook-ping"), "v1,AAAA") == 400
    assert receiver.handled == []


@pytest.mark.parametrize(("length", "status"), [("-1", 400), ("invalid", 400), ("1048577", 413)])
def test_refuses_invalid_body_lengths(receiver: Receiver, length: str, status: int) -> None:
    request = urllib.request.Request(  # noqa: S310
        receiver.url, method="POST", headers={"Content-Length": length}
    )
    with pytest.raises(urllib.error.HTTPError) as raised:
        urllib.request.urlopen(request, timeout=1)  # noqa: S310
    assert raised.value.code == status


def test_skips_an_older_event_of_the_same_listing(receiver: Receiver) -> None:
    receiver.deliver(event("00000000-0000-4000-8000-000000000002", "2026-11-15T10:30:00.000Z"))
    receiver.deliver(event("00000000-0000-4000-8000-000000000001", "2026-11-15T10:20:00.000Z"))
    assert [e["timestamp"] for e in receiver.handled] == ["2026-11-15T10:30:00.000Z"]


def test_answers_500_when_the_event_cannot_be_stored(
    receiver: Receiver, caplog: pytest.LogCaptureFixture
) -> None:
    receiver.inbox.close()  # the database is gone: the event cannot be stored durably
    created = fixture("webhook-listing-created")
    assert receiver.deliver(created) == 500
    assert receiver.handled == []
    assert [r.getMessage() for r in caplog.records] == [f"Could not store {created['id']}"]


def test_answers_405_to_anything_but_post(receiver: Receiver) -> None:
    with pytest.raises(urllib.error.HTTPError) as raised:
        urllib.request.urlopen(receiver.url)  # noqa: S310
    assert raised.value.code == 405
