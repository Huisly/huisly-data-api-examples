"""A webhook endpoint for listing events, on the standard library alone.

    HUISLY_WEBHOOK_SECRET=whsec_... uv run webhook-receiver   # listens on PORT, default 8080

Huisly needs a public HTTPS URL on port 443 or 8443: run this behind your TLS proxy, or a tunnel
while you develop. Send a test event (`webhook.ping`) from the console to try it.

What it does, as the delivery rules ask:
- verifies the signature on the raw body before trusting anything;
- answers 204 at once and handles the event on a worker thread (Huisly waits 15 seconds at most);
- drops a repeat of an event it has seen (delivery is at least once) and an event older than one
  it already handled for the same listing (delivery is not in order).
Both memories are in-process here. Keep them in your database in production, so a restart or a
second instance does not handle an event twice.
"""

from __future__ import annotations

import contextlib
import logging
import os
import queue
import sys
import threading
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from huisly_examples.webhook import (
    WebhookEvent,
    WebhookVerificationError,
    secret_key,
    verify_webhook,
)

MAX_BODY_BYTES = 1024 * 1024
log = logging.getLogger("huisly.webhooks")

EventHandler = Callable[[WebhookEvent], None]


class EventLedger:
    """Remembers handled event ids and the newest event time per listing. Thread-safe."""

    def __init__(self, max_ids: int = 10_000) -> None:
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._newest_by_listing: dict[str, datetime] = {}
        self._max_ids = max_ids
        self._lock = threading.Lock()

    def accept(self, event: WebhookEvent) -> bool:
        """True the first time an event comes, unless a newer event of its listing came first."""
        with self._lock:
            if event["id"] in self._seen:
                return False
            self._seen[event["id"]] = None
            if len(self._seen) > self._max_ids:
                self._seen.popitem(last=False)
            listing = event["data"].get("listing")
            if not isinstance(listing, dict) or not isinstance(listing.get("id"), str):
                return True
            at = datetime.fromisoformat(event["timestamp"])
            newest = self._newest_by_listing.get(listing["id"])
            if newest is not None and newest > at:
                return False
            self._newest_by_listing[listing["id"]] = at
            return True


class WebhookServer(ThreadingHTTPServer):
    """Verifies, acknowledges and queues events; `on_event` runs on one worker thread."""

    def __init__(
        self,
        address: tuple[str, int],
        secret: str,
        on_event: EventHandler,
        ledger: EventLedger | None = None,
    ) -> None:
        secret_key(secret)
        super().__init__(address, _Handler)
        self.secret = secret
        self.ledger = ledger or EventLedger()
        self.events: queue.Queue[WebhookEvent] = queue.Queue()
        self._on_event = on_event
        threading.Thread(target=self._work, name="webhook-worker", daemon=True).start()

    def _work(self) -> None:
        while True:
            event = self.events.get()
            try:
                self._on_event(event)
            except Exception:
                # Already acknowledged: record the failure and recover from your own log.
                log.exception("Handling %s %s failed", event["type"], event["id"])
            finally:
                self.events.task_done()


class _Handler(BaseHTTPRequestHandler):
    server: WebhookServer
    timeout = 10

    def do_POST(self) -> None:
        content_length = self.headers.get("Content-Length", "")
        if (
            "Transfer-Encoding" in self.headers
            or len(self.headers.get_all("Content-Length", [])) != 1
            or not content_length.isascii()
            or not content_length.isdigit()
        ):
            self._reply(400)
            return
        try:
            length = int(content_length)
        except ValueError:
            self._reply(413)
            return
        if length > MAX_BODY_BYTES:
            self._reply(413)
            return
        try:
            raw_body = self.rfile.read(length)
            if len(raw_body) != length:
                self._reply(400)
                return
            event = verify_webhook(self.server.secret, self.headers, raw_body)
        except WebhookVerificationError:
            self._reply(400)
            return
        # Acknowledge first: anything but a 2xx within 15 seconds is retried.
        self._reply(204)
        if self.server.ledger.accept(event):
            self.server.events.put(event)

    def _method_not_allowed(self) -> None:
        self._reply(405, {"Allow": "POST"})

    do_GET = do_PUT = do_PATCH = do_DELETE = _method_not_allowed

    def _reply(self, status: int, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        log.debug(format, *args)


def log_event(event: WebhookEvent) -> None:
    listing = event["data"].get("listing") or {}
    if event["type"].startswith("listing."):
        log.info(
            "%s %s %s state=%s",
            event["timestamp"],
            event["type"],
            listing.get("id"),
            listing.get("state"),
        )
    elif event["type"] == "webhook.ping":
        log.info("%s ping received; the endpoint works", event["timestamp"])
    else:  # credits.low, credits.exhausted and any type added later
        log.info("%s %s", event["timestamp"], event["type"])


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    secret = os.environ.get("HUISLY_WEBHOOK_SECRET", "").strip()
    if not secret:
        print(
            "Set HUISLY_WEBHOOK_SECRET to the endpoint's signing secret (whsec_...).",
            file=sys.stderr,
        )
        return 1
    port = int(os.environ.get("PORT", "8080"))
    server = WebhookServer(("", port), secret, log_event)
    log.info("Listening for Huisly webhooks on http://localhost:%d/", port)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
