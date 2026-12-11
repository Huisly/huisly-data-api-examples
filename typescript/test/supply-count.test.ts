import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { createClient } from "../src/client.ts";
import { countSupply, findMunicipality, PageLimitError, toCsv } from "../src/supply-count.ts";
import { fixture, mockApi } from "./helpers.ts";

const amsterdam = { slug: "amsterdam-gsxxzjaz98rj", displayName: "Amsterdam" };

describe("supply count", () => {
	it("follows the cursor and counts listings and homes per district", async () => {
		await using api = await mockApi([
			{ body: fixture("listings-page-1") },
			{ body: fixture("listings-page-2") },
		]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		const { rows, creditsUsed } = await countSupply(client, [amsterdam], "for-sale", 10);

		assert.equal(creditsUsed, 2);
		assert.deepEqual(api.requests[0]?.body, {
			listingType: "for-sale",
			places: [{ type: "municipality", slug: amsterdam.slug }],
			limit: 50,
		});
		assert.equal(
			(api.requests[1]?.body as { cursor?: string } | undefined)?.cursor,
			"eyJsaXN0ZWRBdCI6IjIwMjYtMTEtMDgifQ",
		);
		assert.deepEqual(
			rows.map((r) => [r.district.displayName, r.listings, r.properties]),
			[
				["(unknown)", 1, 1],
				["Grachtengordel-West", 3, 2],
				["Jordaan", 1, 1],
			],
		);
	});

	it("stops at the page limit instead of returning a partial count", async () => {
		await using api = await mockApi([{ body: fixture("listings-page-1") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		await assert.rejects(countSupply(client, [amsterdam], "for-sale", 1), PageLimitError);
		assert.equal(api.requests.length, 1);
	});

	it("searches at most 10 municipalities per request", async () => {
		const empty = { data: [], pagination: { nextCursor: null, limit: 50 } };
		await using api = await mockApi([{ body: empty }, { body: empty }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		const places = Array.from({ length: 11 }, (_, i) => ({ slug: `m${i}`, displayName: `M${i}` }));
		await countSupply(client, places, "for-rent", 10);
		assert.deepEqual(
			api.requests.map((r) => (r.body as { places: unknown[] }).places.length),
			[10, 1],
		);
	});

	it("resolves a name to the municipality, not the town of the same name", async () => {
		await using api = await mockApi([{ body: fixture("places-search") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		const place = await findMunicipality(client, "amsterdam");
		assert.equal(place.slug, amsterdam.slug);
	});

	it("names what it found when no municipality matches", async () => {
		await using api = await mockApi([{ body: fixture("places-search") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		await assert.rejects(findMunicipality(client, "Grachtengordel-West"), /Grachtengordel-West \(district\)/);
	});

	it("writes RFC 4180 CSV and defuses spreadsheet formulas", () => {
		const csv = toCsv(
			[
				{
					listingType: "for-rent",
					municipality: { slug: "a", displayName: "Bergen (NH.)" },
					district: { slug: "＝district", displayName: '=HYPERLINK("x"), "quoted"' },
					listings: 2,
					properties: 1,
				},
			],
			"2026-12-07",
		);
		assert.equal(
			csv,
			"counted_on,listing_type,municipality_slug,municipality,district_slug,district,listings,properties\r\n" +
				'2026-12-07,for-rent,a,Bergen (NH.),\'＝district,"\'=HYPERLINK(""x""), ""quoted""",2,1\r\n',
		);
	});
});
