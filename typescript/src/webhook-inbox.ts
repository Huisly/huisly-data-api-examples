/**
 * A durable inbox for webhook events, on node:sqlite.
 *
 * The receiver stores each verified event here before it answers 2xx, so an acknowledged event
 * survives a crash. The `id` (the `webhook-id`) is the primary key, so a repeated delivery is a
 * no-op, also after a restart. A processor then takes pending events in arrival order and, in one
 * transaction per event, runs your handler, applies the listing to the `listings` table only if
 * the event is newer than what the table holds, and marks the event done.
 */
import { DatabaseSync } from "node:sqlite";
import type { WebhookEvent } from "./webhook.ts";

/** Huisly retries a failed delivery for about 3 days with the same id, so ids are kept 4 days. */
export const RETENTION_MS = 4 * 24 * 60 * 60 * 1000;
/** An event whose handler keeps failing is left in the inbox, marked, after this many tries. */
export const MAX_ATTEMPTS = 5;

/**
 * Runs inside the event's transaction, so keep it quick and synchronous: write to your own tables
 * or enqueue slow work. If it throws, nothing of the event is committed and it is tried again.
 * `newest` is false for a listing event older than the state already stored for that listing.
 */
export type EventHandler = (event: WebhookEvent, newest: boolean) => void;

const SCHEMA = `
	PRAGMA journal_mode = WAL;
	PRAGMA busy_timeout = 5000;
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
`;

export class WebhookInbox {
	readonly #db: DatabaseSync;

	constructor(path: string) {
		this.#db = new DatabaseSync(path);
		this.#db.exec(SCHEMA);
	}

	/**
	 * Stores the event; true if it is new, false for a repeat. Throws if it cannot be stored, and
	 * then the receiver must not answer 2xx, so Huisly delivers it again.
	 */
	add(event: WebhookEvent, now = Date.now()): boolean {
		const result = this.#db
			.prepare(
				`INSERT INTO inbox (id, type, occurred_at, body, received_at) VALUES (?, ?, ?, ?, ?)
				 ON CONFLICT (id) DO NOTHING`,
			)
			.run(event.id, event.type, Date.parse(event.timestamp), JSON.stringify(event), now);
		return result.changes > 0;
	}

	/** Processes the pending events, oldest first; returns how many were done. */
	drain(handler: EventHandler, now = Date.now()): number {
		const pending = this.#db
			.prepare(
				`SELECT id, body FROM inbox WHERE processed_at IS NULL AND attempts < ?
				 ORDER BY received_at, rowid LIMIT 100`,
			)
			.all(MAX_ATTEMPTS) as { id: string; body: string }[];
		let done = 0;
		for (const row of pending) {
			const event = JSON.parse(row.body) as WebhookEvent;
			try {
				this.#transaction(() => {
					const newest = this.#applyListing(event);
					handler(event, newest);
					this.#db.prepare("UPDATE inbox SET processed_at = ? WHERE id = ?").run(now, event.id);
				});
				done++;
			} catch (error) {
				this.#db.prepare("UPDATE inbox SET attempts = attempts + 1 WHERE id = ?").run(event.id);
				console.error(`Handling ${printable(event.type)} ${printable(event.id)} failed:`, error);
			}
		}
		return done;
	}

	/** Deletes processed events past the retention, so the table stays bounded. */
	prune(now = Date.now()): number {
		return Number(
			this.#db
				.prepare("DELETE FROM inbox WHERE processed_at IS NOT NULL AND received_at < ?")
				.run(now - RETENTION_MS).changes,
		);
	}

	/** The stored state of a listing: the newest event's listing, or undefined. */
	listing(id: string): { eventType: string; listing: Record<string, unknown> } | undefined {
		const row = this.#db.prepare("SELECT event_type, listing FROM listings WHERE id = ?").get(id) as
			| { event_type: string; listing: string }
			| undefined;
		return row && { eventType: row.event_type, listing: JSON.parse(row.listing) };
	}

	pendingCount(): number {
		const row = this.#db.prepare("SELECT count(*) AS n FROM inbox WHERE processed_at IS NULL").get() as {
			n: number;
		};
		return Number(row.n);
	}

	close(): void {
		this.#db.close();
	}

	/** Upserts the listing unless the stored one is newer; true when this event is the newest. */
	#applyListing(event: WebhookEvent): boolean {
		const listing = event.data["listing"] as { id?: unknown } | undefined;
		if (typeof listing?.id !== "string") return true;
		const result = this.#db
			.prepare(
				`INSERT INTO listings (id, occurred_at, event_type, listing) VALUES (?, ?, ?, ?)
				 ON CONFLICT (id) DO UPDATE SET occurred_at = excluded.occurred_at,
				   event_type = excluded.event_type, listing = excluded.listing
				 WHERE excluded.occurred_at > listings.occurred_at`,
			)
			.run(listing.id, Date.parse(event.timestamp), event.type, JSON.stringify(listing));
		return result.changes > 0;
	}

	#transaction(work: () => void): void {
		this.#db.exec("BEGIN IMMEDIATE");
		try {
			work();
			this.#db.exec("COMMIT");
		} catch (error) {
			this.#db.exec("ROLLBACK");
			throw error;
		}
	}
}

/** The longest value from an event that a log line shows. */
export const MAX_LOGGED_LENGTH = 120;

/**
 * A value from an event, safe in a log line. Line breaks and other control characters are escaped,
 * so a crafted value cannot start a fake log line or send terminal escape codes. The value is cut at
 * MAX_LOGGED_LENGTH characters before escaping.
 */
export function printable(value: unknown): string {
	return (
		// Cut by code point, as Python does, so a character is never split.
		Array.from(String(value))
			.slice(0, MAX_LOGGED_LENGTH)
			.join("")
			.replace(/\r/g, "\\r")
			.replace(/\n/g, "\\n")
			// Like Python's str.isprintable: control, format and separator characters, except the space.
			.replace(/(?! )[\p{C}\p{Z}]/gu, (c) => `\\x${(c.codePointAt(0) ?? 0).toString(16).padStart(2, "0")}`)
	);
}
