import assert from "node:assert/strict";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, it } from "node:test";
import type { WebhookEvent } from "../src/webhook.ts";
import {
	MAX_ATTEMPTS,
	MAX_LOGGED_LENGTH,
	printable,
	RETENTION_MS,
	WebhookInbox,
} from "../src/webhook-inbox.ts";
import { fixture } from "./helpers.ts";

const dbPath = () => join(mkdtempSync(join(tmpdir(), "inbox-")), "webhooks.sqlite");

function event(id: string, timestamp: string, state = "available"): WebhookEvent {
	const created = fixture<WebhookEvent>("webhook-listing-created");
	const listing = { ...(created.data["listing"] as object), state };
	return { ...created, id, timestamp, data: { listing } };
}

const LISTING_ID = "0b7c7a8e-4f3e-4a51-9a39-2f1d3f5c6a10";

describe("webhook inbox", () => {
	it("keeps an acknowledged event across a crash and processes it after restart", () => {
		const path = dbPath();
		const before = new WebhookInbox(path);
		assert.equal(before.add(event("00000000-0000-4000-8000-000000000001", "2026-11-15T10:00:00.000Z")), true);
		before.close(); // crash after the 2xx, before processing

		const after = new WebhookInbox(path);
		const handled: string[] = [];
		assert.equal(
			after.drain((e) => handled.push(e.id)),
			1,
		);
		assert.deepEqual(handled, ["00000000-0000-4000-8000-000000000001"]);
		assert.equal(after.pendingCount(), 0);
		after.close();
	});

	it("handles a repeated delivery once, also after a restart", () => {
		const path = dbPath();
		const first = new WebhookInbox(path);
		const created = event("00000000-0000-4000-8000-000000000001", "2026-11-15T10:00:00.000Z");
		assert.equal(first.add(created), true);
		assert.equal(first.add(created), false);
		let calls = 0;
		first.drain(() => calls++);
		first.close();

		const second = new WebhookInbox(path);
		assert.equal(second.add(created), false);
		second.drain(() => calls++);
		assert.equal(calls, 1);
		second.close();
	});

	it("never lets an older event overwrite the newer state of a listing", () => {
		const inbox = new WebhookInbox(":memory:");
		inbox.add(event("00000000-0000-4000-8000-000000000002", "2026-11-15T10:30:00.000Z", "sold"));
		inbox.add(event("00000000-0000-4000-8000-000000000001", "2026-11-15T10:20:00.000Z", "available"));
		const seen: [string, boolean][] = [];
		inbox.drain((e, newest) => seen.push([e.timestamp, newest]));
		assert.deepEqual(seen, [
			["2026-11-15T10:30:00.000Z", true],
			["2026-11-15T10:20:00.000Z", false],
		]);
		assert.equal(inbox.listing(LISTING_ID)?.listing["state"], "sold");
		inbox.close();
	});

	it("rolls back a failed handler and retries it, up to a limit", () => {
		const inbox = new WebhookInbox(":memory:");
		inbox.add(event("00000000-0000-4000-8000-000000000001", "2026-11-15T10:00:00.000Z"));
		const failing = () => {
			throw new Error("downstream is down");
		};
		const { error } = console;
		console.error = () => {};
		try {
			for (let i = 0; i < MAX_ATTEMPTS + 2; i++) assert.equal(inbox.drain(failing), 0);
		} finally {
			console.error = error;
		}
		assert.equal(inbox.listing(LISTING_ID), undefined); // the state change was rolled back too
		assert.equal(inbox.pendingCount(), 1); // kept, marked, for you to look at
		inbox.close();
	});

	it("prunes processed ids only after the retention", () => {
		const inbox = new WebhookInbox(":memory:");
		const t0 = Date.parse("2026-11-15T10:00:00.000Z");
		inbox.add(event("00000000-0000-4000-8000-000000000001", "2026-11-15T10:00:00.000Z"), t0);
		inbox.drain(() => {}, t0);
		assert.equal(inbox.prune(t0 + RETENTION_MS - 1), 0);
		assert.equal(inbox.prune(t0 + RETENTION_MS + 1), 1);
		inbox.close();
	});
});

describe("printable", () => {
	it("escapes line breaks and control characters", () => {
		const forged = "evt_1\r\n2026-11-15 listing.created FAKE\x1b[31m\u2028";
		assert.equal(printable(forged), "evt_1\\r\\n2026-11-15 listing.created FAKE\\x1b[31m\\x2028");
		assert.equal(printable("Hoofdstraat 1, Den Haag"), "Hoofdstraat 1, Den Haag");
	});

	it("caps the length", () => {
		assert.equal(printable("x".repeat(1000)).length, MAX_LOGGED_LENGTH);
		const nearlyFull = "x".repeat(MAX_LOGGED_LENGTH - 1);
		assert.equal(printable(`${nearlyFull}🏠🏠`), `${nearlyFull}🏠`);
	});
});
