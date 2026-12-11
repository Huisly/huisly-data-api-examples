import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { apiKeyFromEnv, createClient, HuislyApiError } from "../src/client.ts";
import { fixture, mockApi } from "./helpers.ts";

describe("client", () => {
	it("sends the API key and returns the JSON body", async () => {
		await using api = await mockApi([{ body: fixture("places-search") }]);
		const client = createClient({ apiKey: "huis_live_test", baseUrl: api.baseUrl });
		const result = await client.get<{ data: unknown[] }>("/data/v1/places/search", { q: "Amsterdam" });
		assert.equal(result.data.length, 3);
		assert.equal(api.requests[0]?.headers["x-api-key"], "huis_live_test");
		assert.match(api.requests[0]?.headers["user-agent"] ?? "", /^huisly-data-api-examples\//);
		assert.equal(api.requests[0]?.url.searchParams.get("q"), "Amsterdam");
	});

	it("waits for Retry-After after a 429, then retries", async () => {
		await using api = await mockApi([
			{ status: 429, body: fixture("error-rate-limited"), headers: { "Retry-After": "7" } },
			{ body: fixture("places-search") },
		]);
		const waits: number[] = [];
		const client = createClient({
			apiKey: "k",
			baseUrl: api.baseUrl,
			wait: async (ms) => waits.push(ms),
		});
		await client.get("/data/v1/places/search", { q: "x" });
		assert.deepEqual(waits, [7000]);
		assert.equal(api.requests.length, 2);
	});

	it("gives up after maxRetries and throws the API's error code", async () => {
		await using api = await mockApi([
			{ status: 500, body: fixture("error-server") },
			{ status: 500, body: fixture("error-server") },
		]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl, maxRetries: 1, wait: async () => {} });
		await assert.rejects(client.get("/data/v1/balance"), { name: "HuislyApiError", code: "internal_error" });
		assert.equal(api.requests.length, 2);
	});

	it("stops when Retry-After exceeds the wait budget", async () => {
		await using api = await mockApi([
			{ status: 429, body: fixture("error-rate-limited"), headers: { "Retry-After": "60" } },
		]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl, wait: async () => assert.fail() });
		await assert.rejects(client.get("/data/v1/balance"), { status: 429, code: "rate_limited" });
		assert.equal(api.requests.length, 1);
	});

	it("does not send an API key to a redirect destination", async () => {
		await using destination = await mockApi([]);
		await using api = await mockApi([{ status: 302, headers: { Location: destination.baseUrl }, body: "" }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		await assert.rejects(client.get("/data/v1/balance"), { status: 302 });
		assert.equal(destination.requests.length, 0);
	});

	it("does not retry a 402", async () => {
		await using api = await mockApi([
			{ status: 402, body: fixture("error-insufficient-credits"), headers: { "X-Request-Id": "req_1" } },
		]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl, wait: async () => {} });
		const error = await client.post("/data/v1/listings/search", {}).catch((e: unknown) => e);
		assert.ok(error instanceof HuislyApiError);
		assert.equal(error.status, 402);
		assert.equal(error.code, "insufficient_credits");
		assert.equal(error.requestId, "req_1");
		assert.equal(api.requests.length, 1);
	});

	it("reports a body that is not the API's error shape", async () => {
		await using api = await mockApi([{ status: 502, body: "<html>Bad gateway</html>" }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl, maxRetries: 0 });
		await assert.rejects(client.get("/data/v1/balance"), { code: "unexpected_response", status: 502 });
	});

	it("reads the key from HUISLY_API_KEY and refuses an empty one", () => {
		assert.equal(apiKeyFromEnv({ HUISLY_API_KEY: " huis_live_x " }), "huis_live_x");
		assert.throws(() => apiKeyFromEnv({}), /HUISLY_API_KEY/);
	});
});
