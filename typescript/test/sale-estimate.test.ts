import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { createClient } from "../src/client.ts";
import { estimateSale, NOTICE } from "../src/sale-estimate.ts";
import { fixture, mockApi } from "./helpers.ts";

describe("sale estimate", () => {
	it("returns the range with its evidence", async () => {
		await using api = await mockApi([{ body: fixture("sale-valuation") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		const result = await estimateSale(client, {
			postalCode: "1015 cc",
			houseNumber: "999",
			houseNumberAddition: "2",
		});
		assert.equal(result.status, "estimate");
		assert.equal(api.requests[0]?.url.pathname, "/data/v1/valuations/lookup");
		assert.deepEqual(Object.fromEntries(api.requests[0]?.url.searchParams ?? []), {
			postalCode: "1015CC",
			houseNumber: "999",
			houseNumberAddition: "2",
		});
		if (result.status !== "estimate") return;
		const { estimate } = result;
		assert.equal(estimate.address, "Keizersgracht 999-2, 1015CC Amsterdam");
		assert.deepEqual(estimate.ranges, [
			{
				basis: "registered_area",
				areaM2: 92,
				lowEur: 390000,
				highEur: 475000,
				pointEur: 430000,
				likelyLowEur: 400000,
				likelyHighEur: 460000,
			},
		]);
		assert.deepEqual([estimate.askingPriceEur, estimate.askingPriceVsRange], [425000, "within"]);
		assert.deepEqual([estimate.testedSales, estimate.shareOfTestedSalesInRange], [105, 0.76]);
		assert.equal(estimate.shareOfTestedSalesInLikelyRange, 0.51);
		assert.equal(estimate.groundLeaseNote, "Assumes any ground lease (erfpacht) is bought off.");
		assert.deepEqual(estimate.sources, ["CBS (CC BY 4.0)"]);
	});

	it("says in every estimate that it is not an appraisal", async () => {
		await using api = await mockApi([{ body: fixture("sale-valuation") }]);
		const result = await estimateSale(createClient({ apiKey: "k", baseUrl: api.baseUrl }), {
			postalCode: "1015CC",
			houseNumber: "999",
		});
		assert.equal(result.status === "estimate" && result.estimate.notice, NOTICE);
		assert.match(NOTICE, /not an appraisal \(taxatie\)/);
	});

	it("lists the candidates of an ambiguous address", async () => {
		await using api = await mockApi([{ status: 409, body: fixture("error-ambiguous-address") }]);
		const result = await estimateSale(createClient({ apiKey: "k", baseUrl: api.baseUrl }), {
			postalCode: "1059XV",
			houseNumber: "49",
		});
		assert.equal(result.status, "ambiguous");
		if (result.status === "ambiguous") {
			assert.deepEqual(
				result.candidates.map((c) => c.houseNumberAddition),
				["1", "2", "H"],
			);
		}
	});

	it("reports an unknown address and a home the model cannot value, both free", async () => {
		await using api = await mockApi([
			{ status: 400, body: fixture("error-unknown-address") },
			{ status: 400, body: fixture("error-valuation-unavailable") },
		]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		assert.deepEqual(await estimateSale(client, { postalCode: "1015CC", houseNumber: "1" }), {
			status: "unknown_address",
		});
		assert.deepEqual(await estimateSale(client, { postalCode: "1015CC", houseNumber: "999" }), {
			status: "valuation_unavailable",
		});
	});

	it("rejects a bad house number before any request", async () => {
		const client = createClient({ apiKey: "k", baseUrl: "http://127.0.0.1:9" });
		await assert.rejects(
			estimateSale(client, { postalCode: "1015CC", houseNumber: "99999a" }),
			/house number/,
		);
	});
});
