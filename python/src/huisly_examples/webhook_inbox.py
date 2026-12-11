"""A durable inbox for webhook events, on sqlite3.

The receiver stores each verified event here before it answers 2xx, so an acknowledged event
survives a crash. The `id` (the `webhook-id`) is the primary key, so a repeated delivery is a
no-op, also after a restart. A processor then takes pending events in arrival order and, in one
transaction per event, runs your handler, applies the listing to the `listings` table only if the
event is newer than what the table holds, and marks the event done.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from huisly_examples.webhook import WebhookEvent

# The longest value from an event that a log line shows.
MAX_LOGGED_LENGTH = 120

# Huisly retries a failed delivery for about 3 days with the same id, so ids are kept 4 days.
RETENTION_SECONDS = 4 * 24 * 60 * 60
# An event whose handler keeps failing is left in the inbox, marked, after this many tries.
MAX_ATTEMPTS = 5

# Runs inside the event's transaction, so keep it quick: write to your own tables or enqueue slow
# work. If it raises, nothing of the event is committed and it is tried again. `newest` is False
# for a listing event older than the state already stored for that listing.
EventHandler = Callable[[WebhookEvent, bool], None]

log = logging.getLogger("huisly.webhooks")

SCHEMA = """
CREATE TABLE IF NOT EXISTS inbox (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    occurred_at INTEGER NOT NULL,
    body TEXT NOT NULL,
    received_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    processed_at INTEGER
);
CREATE INDEX IF NOT EXISTS inbox_pending ON inbox (received_at) WHERE processed_at IS NULL;
CREATE TABLE IF NOT EXISTS listings (
    id TEXT PRIMARY KEY,
    occurred_at INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    listing TEXT NOT NULL
);
"""


def _millis(timestamp: str) -> int:
    return int(datetime.fromisoformat(timestamp).timestamp() * 1000)


class WebhookInbox:
    """Thread-safe: the HTTP threads add, one worker drains."""

    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA busy_timeout = 5000")
        self._db.executescript(SCHEMA)

    def add(self, event: WebhookEvent, now: float | None = None) -> bool:
        """Store the event; True if it is new, False for a repeat.

        Raises if it cannot be stored, and then the receiver must not answer 2xx, so Huisly
        delivers it again.
        """
        received = int((time.time() if now is None else now) * 1000)
        with self._lock:
            cursor = self._db.execute(
                "INSERT INTO inbox (id, type, occurred_at, body, received_at)"
                " VALUES (?, ?, ?, ?, ?)"
                " ON CONFLICT (id) DO NOTHING",
                (
                    event["id"],
                    event["type"],
                    _millis(event["timestamp"]),
                    json.dumps(event),
                    received,
                ),
            )
            return cursor.rowcount > 0

    def drain(self, handler: EventHandler, now: float | None = None) -> int:
        """Process the pending events, oldest first; return how many were done."""
        done_at = int((time.time() if now is None else now) * 1000)
        with self._lock:
            pending = self._db.execute(
                "SELECT body FROM inbox WHERE processed_at IS NULL AND attempts < ?"
                " ORDER BY received_at, rowid LIMIT 100",
                (MAX_ATTEMPTS,),
            ).fetchall()
        done = 0
        for (body,) in pending:
            event: WebhookEvent = json.loads(body)
            try:
                with self._transaction():
                    newest = self._apply_listing(event)
                    handler(event, newest)
                    self._db.execute(
                        "UPDATE inbox SET processed_at = ? WHERE id = ?", (done_at, event["id"])
                    )
                done += 1
            except Exception:
                with self._lock:
                    self._db.execute(
                        "UPDATE inbox SET attempts = attempts + 1 WHERE id = ?", (event["id"],)
                    )
                log.exception(
                    "Handling %s %s failed", printable(event["type"]), printable(event["id"])
                )
        return done

    def prune(self, now: float | None = None) -> int:
        """Delete processed events past the retention, so the table stays bounded."""
        cutoff = int(((time.time() if now is None else now) - RETENTION_SECONDS) * 1000)
        with self._lock:
            return self._db.execute(
                "DELETE FROM inbox WHERE processed_at IS NOT NULL AND received_at < ?", (cutoff,)
            ).rowcount

    def listing(self, listing_id: str) -> tuple[str, dict[str, Any]] | None:
        """The stored state of a listing, as (event type, listing), or None."""
        with self._lock:
            row = self._db.execute(
                "SELECT event_type, listing FROM listings WHERE id = ?", (listing_id,)
            ).fetchone()
        return None if row is None else (row[0], json.loads(row[1]))

    def pending_count(self) -> int:
        with self._lock:
            (count,) = self._db.execute(
                "SELECT count(*) FROM inbox WHERE processed_at IS NULL"
            ).fetchone()
        return int(count)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def _apply_listing(self, event: WebhookEvent) -> bool:
        """Upsert the listing unless the stored one is newer; True when this event is newest."""
        listing = event["data"].get("listing")
        if not isinstance(listing, dict) or not isinstance(listing.get("id"), str):
            return True
        cursor = self._db.execute(
            "INSERT INTO listings (id, occurred_at, event_type, listing) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (id) DO UPDATE SET occurred_at = excluded.occurred_at,"
            " event_type = excluded.event_type, listing = excluded.listing"
            " WHERE excluded.occurred_at > listings.occurred_at",
            (listing["id"], _millis(event["timestamp"]), event["type"], json.dumps(listing)),
        )
        return cursor.rowcount > 0

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")


def printable(value: object) -> str:
    """A value from an event, safe in a log line.

    Line breaks and other control characters are escaped, so a crafted value cannot start a fake
    log line or send terminal escape codes. The value is cut at MAX_LOGGED_LENGTH characters
    before escaping.
    """
    text = str(value)[:MAX_LOGGED_LENGTH].replace("\r", "\\r").replace("\n", "\\n")
    return "".join(c if c.isprintable() else f"\\x{ord(c):02x}" for c in text)
