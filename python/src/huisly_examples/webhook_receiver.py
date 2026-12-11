"""A webhook endpoint for listing events, on the standard library alone.

    HUISLY_WEBHOOK_SECRET=whsec_... uv run webhook-receiver

It listens on PORT (default 8080) and keeps its inbox in HUISLY_WEBHOOK_DB (default
webhooks.sqlite). Huisly needs a public HTTPS URL on port 443 or 8443: run this behind your TLS
proxy, or a tunnel while you develop, and send a test event (`webhook.ping`) from the console.

What it does, as the delivery rules ask:
- verifies the signature on the raw body before trusting anything;
- stores the event in a durable inbox, and only then answers 204; if storing fails it answers
  500, so Huisly delivers the event again;
- processes the inbox on a worker thread (Huisly waits 15 seconds at most), and retries what
  failed every few seconds. See webhook_inbox.py for repeats and ordering.
"""

from __future__ import annotations

import contextlib
import logging
import os
import socketserver
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from huisly_examples.webhook import (
    WebhookEvent,
    WebhookVerificationError,
    secret_key,
    verify_webhook,
)
from huisly_examples.webhook_inbox import EventHandler, WebhookInbox, printable

MAX_BODY_BYTES = 1024 * 1024
RETRY_INTERVAL_SECONDS = 5
log = logging.getLogger("huisly.webhooks")


class WebhookServer(ThreadingHTTPServer):
    """Verifies and stores events; a worker thread processes the inbox."""

    def __init__(
        self,
        address: tuple[str, int],
        secret: str,
        inbox: WebhookInbox,
        on_event: EventHandler,
        *,
        worker: bool = True,
    ) -> None:
        secret_key(secret)
        super().__init__(address, _Handler)
        self.secret = secret
        self.inbox = inbox
        self.wake = threading.Event()
        self._on_event = on_event
        if worker:
            threading.Thread(target=self._work, name="webhook-worker", daemon=True).start()

    def server_bind(self) -> None:
        # HTTPServer.server_bind also does a reverse DNS lookup of the host name, which can take
        # seconds; the receiver never uses that name.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "localhost", self.server_address[1]

    def process_pending(self) -> int:
        return self.inbox.drain(self._on_event)

    def _work(self) -> None:
        # Also picks up what a crash left pending; retries failures every few seconds.
        while True:
            try:
                self.process_pending()
                self.inbox.prune()
            except Exception:
                log.exception("Processing the inbox failed; the events stay stored")
            self.wake.wait(RETRY_INTERVAL_SECONDS)
            self.wake.clear()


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
        try:
            self.server.inbox.add(event)
        except Exception:
            log.exception("Could not store %s", printable(event["id"]))
            self._reply(500)
            return
        # Stored durably (or already stored): now acknowledge, then process on the worker.
        self._reply(204)
        self.server.wake.set()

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


def log_event(event: WebhookEvent, newest: bool) -> None:
    listing = event["data"].get("listing") or {}
    if event["type"].startswith("listing."):
        log.info(
            "%s %s %s state=%s%s",
            printable(event["timestamp"]),
            printable(event["type"]),
            printable(listing.get("id")),
            printable(listing.get("state")),
            "" if newest else " (older than stored state, skipped)",
        )
    elif event["type"] == "webhook.ping":
        log.info("%s ping received; the endpoint works", printable(event["timestamp"]))
    else:  # credits.low, credits.exhausted and any type added later
        log.info("%s %s", printable(event["timestamp"]), printable(event["type"]))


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
    inbox = WebhookInbox(os.environ.get("HUISLY_WEBHOOK_DB", "webhooks.sqlite"))
    server = WebhookServer(("", port), secret, inbox, log_event)
    log.info("Listening for Huisly webhooks on http://localhost:%d/", port)
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
