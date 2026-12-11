import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { checkAddress, normalizePostalCode } from "../src/address-check.ts";
import { createClient } from "../src/client.ts";
import { fixture, mockApi } from "./helpers.ts";

async function check(
	reply: { status?: number; body: unknown },
	query = { postalCode: "1015 cc", houseNumber: "999" },
) {
	const api = await mockApi([reply]);
	try {
		const result = await checkAddress(createClient({ apiKey: "k", baseUrl: api.baseUrl }), query);
		return { result, request: api.requests[0] };
	} finally {
		await api[Symbol.asyncDispose]();
	}
}

describe("address check", () => {
	it("returns the BAG ids, the WOZ value and the energy label", async () => {
		const { result, request } = await check({ body: fixture("property") });
		assert.equal(request?.url.pathname, "/data/v1/properties/lookup");
		assert.equal(request?.url.searchParams.get("postalCode"), "1015CC");
		assert.equal(request?.url.searchParams.has("houseLetter"), false);
		assert.deepEqual(result, {
			status: "found",
			check: {
				propertySlug: "amsterdam-keizersgracht-999-2-k8d3m2p9x4qz",
				address: "Keizersgracht 999-2, 1015CC Amsterdam",
				bagVerblijfsobjectId: "0363019999999999",
				bagNummeraanduidingId: "0363200000999999",
				woz: { value: 585000, referenceDate: "2025-01-01" },
				energyLabel: {
					energyClass: "B",
					registeredOn: "2024-09-12",
					validUntil: "2034-09-12",
					source: "Rijksdienst voor Ondernemend Nederland (RVO), EP-Online",
				},
			},
		});
	});

	it("picks the newest WOZ value, whatever the order", async () => {
		const { result } = await check({ body: fixture("property-several-woz") });
		assert.equal(result.status, "found");
		assert.deepEqual(result.status === "found" && result.check.woz, {
			value: 585000,
			referenceDate: "2025-01-01",
		});
	});

	it("says null when there is no label or WOZ value", async () => {
		const { result } = await check({ body: fixture("property-without-label-or-woz") });
		assert.ok(result.status === "found");
		assert.equal(result.check.woz, null);
		assert.equal(result.check.energyLabel, null);
	});

	it("lists the candidates of an ambiguous address", async () => {
		const { result } = await check({ status: 409, body: fixture("error-ambiguous-address") });
		assert.ok(result.status === "ambiguous");
		assert.deepEqual(
			result.candidates.map((c) => c.houseNumberAddition),
			["1", "2", "H"],
		);
	});

	it("reports an unknown address", async () => {
		const { result } = await check({ status: 400, body: fixture("error-unknown-address") });
		assert.deepEqual(result, { status: "unknown_address" });
	});

	it("sends the letter and addition when given", async () => {
		const { request } = await check({ body: fixture("property") }, {
			postalCode: "1015CC",
			houseNumber: "999",
			houseNumberAddition: " 2 ",
		} as never);
		assert.equal(request?.url.searchParams.get("houseNumberAddition"), "2");
	});

	it("rejects input that cannot be a Dutch address before spending a request", async () => {
		assert.throws(() => normalizePostalCode("0123AB"), RangeError);
		assert.throws(() => normalizePostalCode("1015C"), RangeError);
		assert.equal(normalizePostalCode(" 1015 cc "), "1015CC");
		const client = createClient({ apiKey: "k", baseUrl: "http://127.0.0.1:9" });
		await assert.rejects(checkAddress(client, { postalCode: "1015CC", houseNumber: "0" }), RangeError);
	});
});
