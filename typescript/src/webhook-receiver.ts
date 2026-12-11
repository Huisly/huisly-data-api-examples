/**
 * A webhook endpoint for listing events, on node:http alone.
 *
 *   HUISLY_WEBHOOK_SECRET=whsec_... node src/webhook-receiver.ts   # listens on PORT, default 8080
 *
 * Huisly needs a public HTTPS URL on port 443 or 8443: run this behind your TLS proxy, or a tunnel
 * while you develop. Send a test event (`webhook.ping`) from the console to try it.
 *
 * What it does, as the delivery rules ask:
 * - verifies the signature on the raw body before trusting anything;
 * - answers 204 at once and handles the event afterwards (Huisly waits 15 seconds at most);
 * - drops a repeat of an event it has seen (delivery is at least once) and an event older than one
 *   it already handled for the same listing (delivery is not in order).
 * Both memories are in-process here. Keep them in your database in production, so a restart or a
 * second instance does not handle an event twice.
 */
import { createServer, type IncomingMessage, type Server } from "node:http";
import { secretKey, verifyWebhook, type WebhookEvent, WebhookVerificationError } from "./webhook.ts";

const MAX_BODY_BYTES = 1024 * 1024;

export type EventHandler = (event: WebhookEvent) => void | Promise<void>;

/** Remembers handled event ids and the newest event time per listing. */
export class EventLedger {
	readonly #seen = new Set<string>();
	readonly #newestByListing = new Map<string, string>();
	readonly #maxIds: number;

	constructor(maxIds = 10_000) {
		this.#maxIds = maxIds;
	}

	/** True the first time an event comes, unless a newer event of its listing came first. */
	accept(event: WebhookEvent): boolean {
		if (this.#seen.has(event.id)) return false;
		this.#seen.add(event.id);
		if (this.#seen.size > this.#maxIds) {
			const oldest = this.#seen.values().next().value;
			if (oldest !== undefined) this.#seen.delete(oldest);
		}
		const listingId = listingIdOf(event);
		if (listingId === undefined) return true;
		const newest = this.#newestByListing.get(listingId);
		if (newest !== undefined && Date.parse(newest) > Date.parse(event.timestamp)) return false;
		this.#newestByListing.set(listingId, event.timestamp);
		return true;
	}
}

function listingIdOf(event: WebhookEvent): string | undefined {
	const listing = event.data["listing"] as { id?: unknown } | undefined;
	return typeof listing?.id === "string" ? listing.id : undefined;
}

async function readBody(request: IncomingMessage): Promise<Buffer> {
	const chunks: Buffer[] = [];
	let size = 0;
	for await (const chunk of request.iterator({ destroyOnReturn: false }) as AsyncIterable<Buffer>) {
		size += chunk.length;
		if (size > MAX_BODY_BYTES) throw new RangeError("Body too large");
		chunks.push(chunk);
	}
	return Buffer.concat(chunks);
}

export function createWebhookServer(
	secret: string,
	onEvent: EventHandler,
	ledger = new EventLedger(),
): Server {
	secretKey(secret);
	return createServer(async (request, response) => {
		if (request.method !== "POST") {
			response.writeHead(405, { Allow: "POST" }).end();
			return;
		}
		let event: WebhookEvent;
		try {
			event = verifyWebhook(secret, request.headers, await readBody(request));
		} catch (error) {
			if (error instanceof RangeError) {
				response.writeHead(413, { Connection: "close" }).end();
				return;
			}
			if (!(error instanceof WebhookVerificationError)) {
				console.error("Unreadable webhook request:", error);
			}
			response.writeHead(400).end();
			return;
		}
		// Acknowledge first: anything but a 2xx within 15 seconds is retried.
		response.writeHead(204).end();
		if (!ledger.accept(event)) return;
		try {
			await onEvent(event);
		} catch (error) {
			// The delivery is already acknowledged; record the failure and recover from your own log.
			console.error(`Handling ${event.type} ${event.id} failed:`, error);
		}
	});
}

function logEvent(event: WebhookEvent): void {
	const listing = event.data["listing"] as { id: string; state?: string } | undefined;
	switch (event.type) {
		case "listing.created":
		case "listing.closed":
		case "listing.reopened":
		case "listing.state_changed":
		case "listing.price_changed":
			console.log(`${event.timestamp} ${event.type} ${listing?.id ?? "?"} state=${listing?.state ?? "?"}`);
			break;
		case "webhook.ping":
			console.log(`${event.timestamp} ping received; the endpoint works`);
			break;
		default:
			// credits.low, credits.exhausted and any type added later.
			console.log(`${event.timestamp} ${event.type}`);
	}
}

if (import.meta.main) {
	const secret = process.env["HUISLY_WEBHOOK_SECRET"]?.trim();
	if (!secret) {
		console.error("Set HUISLY_WEBHOOK_SECRET to the endpoint's signing secret (whsec_...).");
		process.exit(1);
	}
	const port = Number(process.env["PORT"] ?? 8080);
	createWebhookServer(secret, logEvent).listen(port, () => {
		console.log(`Listening for Huisly webhooks on http://localhost:${port}/`);
	});
}
