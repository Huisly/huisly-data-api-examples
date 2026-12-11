import assert from "node:assert/strict";
import type { AddressInfo } from "node:net";
import { describe, it } from "node:test";
import { sign, type WebhookEvent } from "../src/webhook.ts";
import { createWebhookServer } from "../src/webhook-receiver.ts";
import { fixture } from "./helpers.ts";

const secret = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw";

async function receiver() {
	const handled: WebhookEvent[] = [];
	const server = createWebhookServer(secret, (event) => {
		handled.push(event);
	});
	await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
	const url = `http://127.0.0.1:${(server.address() as AddressInfo).port}/`;
	async function deliver(event: object, signature?: string) {
		const body = JSON.stringify(event);
		const id = (event as { id: string }).id;
		const timestamp = String(Math.floor(Date.now() / 1000));
		const response = await fetch(url, {
			method: "POST",
			body,
			headers: {
				"content-type": "application/json",
				"webhook-id": id,
				"webhook-timestamp": timestamp,
				"webhook-signature": signature ?? sign(secret, id, timestamp, body),
			},
		});
		await new Promise((resolve) => setImmediate(resolve));
		return response.status;
	}
	return {
		handled,
		deliver,
		url,
		[Symbol.asyncDispose]: () => new Promise<void>((r) => server.close(() => r())),
	};
}

function event(id: string, timestamp: string) {
	return { ...fixture<WebhookEvent>("webhook-listing-created"), id, timestamp };
}

describe("webhook receiver", () => {
	it("acknowledges with 204 and handles a repeated delivery once", async () => {
		await using r = await receiver();
		const created = fixture<WebhookEvent>("webhook-listing-created");
		assert.equal(await r.deliver(created), 204);
		assert.equal(await r.deliver(created), 204);
		assert.equal(r.handled.length, 1);
	});

	it("refuses a bad signature with 400 and handles nothing", async () => {
		await using r = await receiver();
		assert.equal(await r.deliver(fixture("webhook-ping"), "v1,AAAA"), 400);
		assert.equal(r.handled.length, 0);
	});

	it("returns 413 for a body larger than one MiB", async () => {
		await using r = await receiver();
		const response = await fetch(r.url, { method: "POST", body: Buffer.alloc(1024 * 1024 + 1) });
		assert.equal(response.status, 413);
		assert.equal(r.handled.length, 0);
	});

	it("skips an event older than one already handled for the same listing", async () => {
		await using r = await receiver();
		await r.deliver(event("00000000-0000-4000-8000-000000000002", "2026-11-15T10:30:00.000Z"));
		await r.deliver(event("00000000-0000-4000-8000-000000000001", "2026-11-15T10:20:00.000Z"));
		assert.deepEqual(
			r.handled.map((e) => e.timestamp),
			["2026-11-15T10:30:00.000Z"],
		);
	});

	it("answers 405 to anything but POST", async () => {
		await using r = await receiver();
		assert.equal((await fetch(r.url)).status, 405);
	});
});
