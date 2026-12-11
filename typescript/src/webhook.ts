/**
 * Verify a Huisly webhook request. Huisly signs as Standard Webhooks (https://www.standardwebhooks.com):
 * `webhook-signature` holds one or more `v1,<base64>` signatures, separated by spaces, each the
 * HMAC-SHA256 of `<webhook-id>.<webhook-timestamp>.<raw body>` keyed with the bytes of the base64
 * after `whsec_`. For 24 hours after a secret is rotated, the header carries two signatures.
 * Reference: https://docs.huisly.nl/#description/webhooks
 */
import { createHmac, timingSafeEqual } from "node:crypto";

const SECRET_PREFIX = "whsec_";
export const TOLERANCE_SECONDS = 5 * 60;

export class WebhookVerificationError extends Error {
	override readonly name = "WebhookVerificationError";
}

export interface WebhookEvent {
	id: string;
	type: string;
	/** When the change happened (RFC 3339). Not the delivery time. */
	timestamp: string;
	data: Record<string, unknown>;
}

/** Header lookup that works for `IncomingMessage["headers"]` and `Headers` alike. */
export type HeaderSource =
	| { get(name: string): string | null }
	| Record<string, string | string[] | undefined>;

function header(headers: HeaderSource, name: string): string | undefined {
	const value =
		typeof headers.get === "function" ? headers.get(name) : (headers as Record<string, unknown>)[name];
	return typeof value === "string" ? value : undefined;
}

export function secretKey(secret: string): Buffer {
	const encoded = secret.slice(SECRET_PREFIX.length);
	const key = Buffer.from(encoded, "base64");
	if (!secret.startsWith(SECRET_PREFIX) || key.length === 0 || key.toString("base64") !== encoded) {
		throw new Error(`A webhook secret must be "${SECRET_PREFIX}" followed by non-empty base64`);
	}
	return key;
}

/** `v1,<base64>` for this id, timestamp and body. Exported for tests and local senders. */
export function sign(secret: string, id: string, timestamp: string, rawBody: Buffer | string): string {
	const digest = createHmac("sha256", secretKey(secret))
		.update(`${id}.${timestamp}.`)
		.update(rawBody)
		.digest("base64");
	return `v1,${digest}`;
}

/**
 * The event, once the signature and timestamp check out. Pass the body exactly as received:
 * parsing and re-serializing JSON changes the bytes and breaks the signature.
 */
export function verifyWebhook(
	secret: string,
	headers: HeaderSource,
	rawBody: Buffer | string,
	now: Date = new Date(),
): WebhookEvent {
	const id = header(headers, "webhook-id");
	const timestamp = header(headers, "webhook-timestamp");
	const signatures = header(headers, "webhook-signature");
	if (!id || !timestamp || !signatures) {
		throw new WebhookVerificationError("Missing webhook-id, webhook-timestamp or webhook-signature");
	}
	if (!/^\d+$/.test(timestamp) || Math.abs(now.getTime() / 1000 - Number(timestamp)) > TOLERANCE_SECONDS) {
		throw new WebhookVerificationError("Timestamp is not within 5 minutes of now");
	}

	const expected = Buffer.from(sign(secret, id, timestamp, rawBody).slice("v1,".length), "base64");
	const matches = signatures.split(" ").some((candidate) => {
		const [version, encoded] = candidate.split(",", 2);
		if (version !== "v1" || encoded === undefined) return false;
		const actual = Buffer.from(encoded, "base64");
		return actual.length === expected.length && timingSafeEqual(actual, expected);
	});
	if (!matches) {
		throw new WebhookVerificationError("No signature matches");
	}

	let event: Partial<WebhookEvent> | null;
	try {
		event = JSON.parse(rawBody.toString());
	} catch {
		throw new WebhookVerificationError("Body is not JSON");
	}
	if (event?.id !== id) {
		throw new WebhookVerificationError("Body id does not match webhook-id");
	}
	if (
		typeof event.type !== "string" ||
		typeof event.timestamp !== "string" ||
		!/(?:Z|[+-]\d{2}:\d{2})$/i.test(event.timestamp) ||
		!Number.isFinite(Date.parse(event.timestamp)) ||
		typeof event.data !== "object" ||
		event.data === null ||
		Array.isArray(event.data)
	) {
		throw new WebhookVerificationError("Body is missing webhook event fields");
	}
	return event as WebhookEvent;
}
