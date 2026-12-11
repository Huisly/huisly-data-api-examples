import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { createClient } from "../src/client.ts";
import { findPlace, getFigures, toCsv, toRows } from "../src/place-figures.ts";
import type { PlaceInsights } from "../src/types.ts";
import { fixture, mockApi } from "./helpers.ts";

describe("place figures", () => {
	it("resolves a name to a place with figures", async () => {
		await using api = await mockApi([{ body: fixture("places-search") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		// "Amsterdam" is a locality and a municipality; only the municipality has figures.
		assert.deepEqual(await findPlace(client, "amsterdam"), {
			type: "municipality",
			slug: "amsterdam-gsxxzjaz98rj",
		});
		assert.equal(api.requests[0]?.url.searchParams.get("q"), "amsterdam");
	});

	it("takes a type and slug without searching", async () => {
		await using api = await mockApi([]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		assert.deepEqual(await findPlace(client, "neighborhood:langestraat-e-o-jtvr6xz675kh"), {
			type: "neighborhood",
			slug: "langestraat-e-o-jtvr6xz675kh",
		});
		assert.equal(api.requests.length, 0);
	});

	it("refuses a type and slug of another type", async () => {
		await using api = await mockApi([]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		await assert.rejects(
			findPlace(client, "district:jordaan-p3ft6w2aqj8v", "neighborhood"),
			/is a district, not a neighborhood/,
		);
		assert.equal(api.requests.length, 0);
	});

	it("lists the places that share a name", async () => {
		await using api = await mockApi([{ body: fixture("places-search-same-name") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		await assert.rejects(
			findPlace(client, "Centrum"),
			/Centrum \(neighborhood in Amersfoort\) = neighborhood:centrum-q7k2m9x4pd3a, .*neighborhood:centrum-r8n3p2w5te6b/,
		);
	});

	it("names what it found when nothing matches", async () => {
		await using api = await mockApi([{ body: fixture("places-search") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		await assert.rejects(findPlace(client, "Amsterdam", "district"), /found Amsterdam \(locality\)/);
	});

	it("asks for the figures by type and slug", async () => {
		await using api = await mockApi([{ body: fixture("place-insights") }]);
		const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
		const figures = await getFigures(client, { type: "neighborhood", slug: "langestraat-e-o-jtvr6xz675kh" });
		assert.equal(figures.displayName, "Langestraat e.o.");
		assert.equal(api.requests[0]?.url.pathname, "/data/v1/places/insights");
		assert.deepEqual(Object.fromEntries(api.requests[0]?.url.searchParams ?? []), {
			type: "neighborhood",
			slug: "langestraat-e-o-jtvr6xz675kh",
		});
	});

	it("writes one row per figure with the places around it", () => {
		const rows = new Map(toRows(fixture<PlaceInsights>("place-insights")).map((row) => [row[4], row]));
		assert.deepEqual(rows.get("housing.woz_value.average")?.slice(4, 12), [
			"housing.woz_value.average",
			"euro",
			"2025-01-01",
			"2025-12-31",
			"648000",
			"",
			"470000",
			"411000",
		]);
		assert.equal(rows.get("energy_label.homes.labelled_share")?.[8], "82.4");
		assert.deepEqual(rows.get("liveability.score")?.slice(6, 9), ["2024-01-01", "2024-12-31", "4.13"]);
		assert.equal(rows.get("crime.burglary_home")?.[8], "3");
		assert.match(rows.get("crime.burglary_home")?.[13] ?? "", /^Politie \(published by/);
		assert.match(
			rows.get("population.total")?.[13] ?? "",
			/^Centraal Bureau voor de Statistiek \(CBS\), CC-BY-4\.0 \(https:\/\/creativecommons\.org\//,
		);
	});

	it("leaves out liveability and crime when none is held", () => {
		const rows = toRows(fixture<PlaceInsights>("place-insights-without-liveability-or-crime"));
		assert.deepEqual(
			rows.filter((row) => !/^(population|housing|energy)/.test(row[4] ?? "")),
			[],
		);
	});

	it("defuses formulas but keeps negative numbers", () => {
		const row = ["neighborhood", "s", "=cmd", "BU1", "m", "count", "", "", "-12.5", "", "", "", "", "x"];
		const cells = toCsv([row]).split("\r\n")[1]?.split(",");
		assert.deepEqual([cells?.[2], cells?.[8]], ["'=cmd", "-12.5"]);
	});
});
