import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { createClient } from "../src/client.ts";
import { buildSearch, euros, searchListings, streetAddress, toCsv } from "../src/listing-search.ts";
import type { Listing, SearchListingsResponse } from "../src/types.ts";
import { ajv, fixture, mockApi, specSchema } from "./helpers.ts";

const utrecht = { slug: "utrecht-u2z6p8b4cq1n", displayName: "Utrecht" };
const firstListing = () => fixture<SearchListingsResponse>("listings-page-1").data[0] as Listing;

describe("listing search", () => {
	it("opts into versions and filters without changing the sale type", () => {
		const search = buildSearch(utrecht, "for-sale", {
			descriptions: true,
			onlyAuctions: true,
			offeredOn: "funda",
			listedWithinDays: 5,
		});
		assert.deepEqual(search.filters, { onlyAuctions: true });
		assert.equal(search.include, "descriptions");
		assert.equal(search.offeredOn, "funda");
		assert.equal(search.listedWithinDays, 5);
		assert.ok(specSchema("SearchListingsRequest")(search));
	});
	it("builds a search the spec accepts", () => {
		const search = buildSearch(utrecht, "for-rent", {
			propertyTypes: ["apartment", "house", "apartment"],
			minPriceEur: 1000,
			maxPriceEur: 2000,
		});
		assert.deepEqual(search, {
			listingType: "for-rent",
			places: [{ type: "municipality", slug: utrecht.slug }],
			limit: 50,
			filters: { propertyTypes: ["apartment", "house"], minPriceCents: "100000", maxPriceCents: "200000" },
		});
		const validate = specSchema("SearchListingsRequest");
		assert.ok(validate(search), ajv.errorsText(validate.errors));
	});

	it("leaves filters out when none are given", () => {
		const search = buildSearch(utrecht, "for-sale");
		assert.equal("filters" in search, false);
		assert.ok(specSchema("SearchListingsRequest")(search));
	});

	it("follows the cursor and pauses between pages", async () => {
		await using api = await mockApi([
			{ body: fixture("listings-page-1") },
			{ body: fixture("listings-page-2") },
		]);
		const pauses: number[] = [];
		const search = buildSearch(utrecht, "for-sale");
		const result = await searchListings(
			createClient({ apiKey: "k", baseUrl: api.baseUrl }),
			search,
			5,
			1.5,
			(ms) => {
				pauses.push(ms);
				return Promise.resolve();
			},
		);
		assert.deepEqual([result.pages, result.moreAvailable, result.listings.length], [2, false, 5]);
		assert.deepEqual(pauses, [1500]);
		assert.deepEqual(api.requests[0]?.body, search);
		assert.deepEqual(api.requests[1]?.body, { ...search, cursor: "eyJsaXN0ZWRBdCI6IjIwMjYtMTEtMDgifQ" });
	});

	it("refuses a page cap below one", async () => {
		await using api = await mockApi([]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		for (const cap of [0, 1.1, Number.POSITIVE_INFINITY]) {
			await assert.rejects(searchListings(client, buildSearch(utrecht, "for-sale"), cap), /maxPages/);
		}
		assert.equal(api.requests.length, 0);
	});

	it("keeps the newest page when the page cap stops it", async () => {
		await using api = await mockApi([{ body: fixture("listings-page-1") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		const result = await searchListings(client, buildSearch(utrecht, "for-sale"), 1, 0);
		assert.deepEqual([result.pages, result.moreAvailable, result.listings.length], [1, true, 3]);
		assert.equal(api.requests.length, 1);
	});

	it("formats prices in euros without float rounding", () => {
		assert.deepEqual(
			[euros("42500000"), euros("145050"), euros("5"), euros(null)],
			["425000", "1450.50", "0.05", ""],
		);
	});

	it("writes one CSV row per listing", () => {
		const listing = firstListing();
		assert.equal(streetAddress(listing), "Keizersgracht 999-2");
		listing.bedrooms = null;
		assert.equal(
			toCsv([listing]),
			"listed_at,listing_type,property_type,state,price_eur,living_area_m2,bedrooms,rooms,energy_label," +
				"address,postal_code,locality,district,neighborhood,property_slug,listing_id,source_url\r\n" +
				"2026-11-08T16:04:46.864Z,for-sale,apartment,available,425000,92,,3,c,Keizersgracht 999-2,1015 CC," +
				"Amsterdam,Grachtengordel-West,Langestraat e.o.,amsterdam-keizersgracht-999-2-k8d3m2p9x4qz," +
				"0b7c7a8e-4f3e-4a51-9a39-2f1d3f5c6a10," +
				"https://www.example.com/koop/amsterdam/appartement-keizersgracht-999-2/\r\n",
		);
	});

	it("defuses formulas in CSV cells", () => {
		const listing = firstListing();
		listing.location.district = { slug: "x", displayName: "=1+1" };
		listing.location.neighborhood = { slug: "y", displayName: "  @SUM(A1)" };
		const csv = toCsv([listing]);
		assert.match(csv, /,'=1\+1,/);
		assert.match(csv, /,' {2}@SUM\(A1\),/);
	});
});
