import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { type HeaderSource, sign, verifyWebhook, WebhookVerificationError } from "../src/webhook.ts";
import { fixture } from "./helpers.ts";

const secret = "whsec_MfKQ9r8GKYqrTwjUPD8ILPZIo2LaLaSw";
const body = JSON.stringify(fixture("webhook-listing-created"));
const id = "3f6d8a52-91c4-4b0e-8f1a-5d2c7e9b4a10";
const timestamp = "1794738068";
const now = new Date(Number(timestamp) * 1000);

function headers(signature = sign(secret, id, timestamp, body)) {
	return { "webhook-id": id, "webhook-timestamp": timestamp, "webhook-signature": signature };
}

describe("webhook signatures", () => {
	it("matches the Standard Webhooks test vector", () => {
		assert.equal(
			sign(secret, "msg_p5jXN8AQM9LWM0D4loKWxJek", "1614265330", '{"test": 2432232314}'),
			"v1,g0hM9SsE+OTPJTGt/tmIKtSyZlE3uFJELVlNIOLJ1OE=",
		);
	});

	it("accepts a signed request and returns the event", () => {
		const event = verifyWebhook(secret, headers(), Buffer.from(body), now);
		assert.equal(event.type, "listing.created");
	});

	it("rejects an empty or malformed signing key", () => {
		for (const suffix of ["", "?"]) {
			assert.throws(() => verifyWebhook(`whsec_${suffix}`, headers(), body, now), /non-empty base64/);
		}
	});

	it("reads a Headers object as well as node's header record", () => {
		assert.equal(verifyWebhook(secret, new Headers(headers()), body, now).id, id);
	});

	it("accepts the second signature during a secret rotation", () => {
		const other = "whsec_dGhlIG9sZCBzZWNyZXQgb2YgdGhpcyBlbmRwb2ludA==";
		const both = `${sign(other, id, timestamp, body)} ${sign(secret, id, timestamp, body)}`;
		assert.equal(verifyWebhook(secret, headers(both), body, now).id, id);
	});

	const tampered: [string, () => [HeaderSource, string]][] = [
		["a changed body", () => [headers(), body.replace("42500000", "1")]],
		["a signature by another secret", () => [headers(sign("whsec_b3RoZXI=", id, timestamp, body)), body]],
		[
			"an unknown signature version",
			() => [headers(sign(secret, id, timestamp, body).replace("v1,", "v2,")), body],
		],
		["a missing signature header", () => [{ "webhook-id": id, "webhook-timestamp": timestamp }, body]],
	];
	for (const [name, mutate] of tampered) {
		it(`rejects ${name}`, () => {
			const [h, b] = mutate();
			assert.throws(() => verifyWebhook(secret, h, b, now), WebhookVerificationError);
		});
	}

	it("rejects a timestamp more than 5 minutes off, either way", () => {
		for (const offset of [-301, 301]) {
			const at = new Date(now.getTime() + offset * 1000);
			assert.throws(() => verifyWebhook(secret, headers(), body, at), /5 minutes/);
		}
		assert.doesNotThrow(() => verifyWebhook(secret, headers(), body, new Date(now.getTime() + 300_000)));
	});

	it("rejects a body whose id is not the webhook-id", () => {
		const other = body.replace(id, "00000000-0000-4000-8000-000000000000");
		const h = headers(sign(secret, id, timestamp, other));
		assert.throws(() => verifyWebhook(secret, h, other, now), /does not match/);
	});

	it("rejects signed JSON missing event fields", () => {
		const incomplete = JSON.stringify({ id });
		const h = headers(sign(secret, id, timestamp, incomplete));
		assert.throws(() => verifyWebhook(secret, h, incomplete, now), /missing webhook event fields/);
	});
});
