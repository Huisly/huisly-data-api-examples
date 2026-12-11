/**
 * A webhook endpoint for listing events, on node:http and node:sqlite alone.
 *
 *   HUISLY_WEBHOOK_SECRET=whsec_... node src/webhook-receiver.ts
 *
 * It listens on PORT (default 8080) and keeps its inbox in HUISLY_WEBHOOK_DB (default
 * webhooks.sqlite). Huisly needs a public HTTPS URL on port 443 or 8443: run this behind your TLS
 * proxy, or a tunnel while you develop, and send a test event (`webhook.ping`) from the console.
 *
 * What it does, as the delivery rules ask:
 * - verifies the signature on the raw body before trusting anything;
 * - stores the event in a durable inbox, and only then answers 204; if storing fails it answers
 *   500, so Huisly delivers the event again;
 * - processes the inbox right after, outside the request (Huisly waits 15 seconds at most), and
 *   retries what failed every few seconds. See webhook-inbox.ts for repeats and ordering.
 */
import { createServer, type IncomingMessage, type Server } from "node:http";
import { secretKey, verifyWebhook, type WebhookEvent, WebhookVerificationError } from "./webhook.ts";
import { type EventHandler, printable, WebhookInbox } from "./webhook-inbox.ts";

const MAX_BODY_BYTES = 1024 * 1024;
const RETRY_INTERVAL_MS = 5_000;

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

export function createWebhookServer(secret: string, inbox: WebhookInbox, onEvent: EventHandler): Server {
	secretKey(secret);
	let scheduled = false;
	const drain = () => {
		scheduled = false;
		try {
			inbox.drain(onEvent);
		} catch (error) {
			// The inbox is unreadable (disk, permissions): the events stay stored; try again later.
			console.error("Processing the inbox failed:", error);
		}
	};
	// Retries failed events and prunes old ids; also picks up what a crash left pending.
	const timer = setInterval(() => {
		drain();
		try {
			inbox.prune();
		} catch (error) {
			console.error("Pruning the inbox failed:", error);
		}
	}, RETRY_INTERVAL_MS).unref();
	setImmediate(drain);

	const server = createServer(async (request, response) => {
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
		try {
			inbox.add(event);
		} catch (error) {
			console.error(`Could not store ${printable(event.id)}:`, error);
			response.writeHead(500).end();
			return;
		}
		// Stored durably (or already stored): now acknowledge, then process outside the request.
		response.writeHead(204).end();
		if (!scheduled) {
			scheduled = true;
			setImmediate(drain);
		}
	});
	server.on("close", () => clearInterval(timer));
	return server;
}

function logEvent(event: WebhookEvent, newest: boolean): void {
	const listing = event.data["listing"] as { id: string; state?: string } | undefined;
	switch (event.type) {
		case "listing.created":
		case "listing.closed":
		case "listing.reopened":
		case "listing.state_changed":
		case "listing.price_changed":
			console.log(
				`${printable(event.timestamp)} ${event.type} ${printable(listing?.id ?? "?")} state=${printable(listing?.state ?? "?")}${newest ? "" : " (older than stored state, skipped)"}`,
			);
			break;
		case "webhook.ping":
			console.log(`${printable(event.timestamp)} ping received; the endpoint works`);
			break;
		default:
			// credits.low, credits.exhausted and any type added later.
			console.log(`${printable(event.timestamp)} ${printable(event.type)}`);
	}
}

if (import.meta.main) {
	const secret = process.env["HUISLY_WEBHOOK_SECRET"]?.trim();
	if (!secret) {
		console.error("Set HUISLY_WEBHOOK_SECRET to the endpoint's signing secret (whsec_...).");
		process.exit(1);
	}
	const port = Number(process.env["PORT"] ?? 8080);
	const inbox = new WebhookInbox(process.env["HUISLY_WEBHOOK_DB"] ?? "webhooks.sqlite");
	createWebhookServer(secret, inbox, logEvent).listen(port, () => {
		console.log(`Listening for Huisly webhooks on http://localhost:${port}/`);
	});
}
