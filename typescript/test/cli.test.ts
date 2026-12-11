import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, it } from "node:test";
import { promisify } from "node:util";
import { fixture, mockApi } from "./helpers.ts";

const run = promisify(execFile);

function cli(script: string, args: string[], baseUrl: string, cwd?: string) {
	return run(process.execPath, [new URL(`../src/${script}`, import.meta.url).pathname, ...args], {
		env: { PATH: process.env["PATH"], HUISLY_API_KEY: "huis_live_test", HUISLY_API_BASE_URL: baseUrl },
		...(cwd === undefined ? {} : { cwd }),
	});
}

async function tempDir() {
	const path = await mkdtemp(join(tmpdir(), "huisly-examples-"));
	return { path, [Symbol.asyncDispose]: () => rm(path, { recursive: true, force: true }) };
}

describe("command line", () => {
	it("address-check prints the result as JSON", async () => {
		await using api = await mockApi([{ body: fixture("property") }]);
		const { stdout } = await cli("address-check.ts", ["1015CC", "999", "--addition", "2"], api.baseUrl);
		assert.equal(JSON.parse(stdout).check.bagVerblijfsobjectId, "0363019999999999");
	});

	it("supply-count prints CSV and the credits it used", async () => {
		await using api = await mockApi([
			{ body: fixture("places-search") },
			{ body: fixture("listings-page-1") },
			{ body: fixture("listings-page-2") },
		]);
		const { stdout, stderr } = await cli("supply-count.ts", ["Amsterdam", "--type", "for-sale"], api.baseUrl);
		assert.equal(stdout.trim().split("\r\n").length, 4);
		assert.match(stderr, /5 for-sale listings in 3 districts; 2 credits used/);
	});

	it("listing-search writes CSV and JSON", async () => {
		await using api = await mockApi([
			{ body: fixture("places-search") },
			{ body: fixture("listings-page-1") },
			{ body: fixture("listings-page-2") },
		]);
		await using dir = await tempDir();
		const args = ["Amsterdam", "--type", "for-sale", "--max-price", "500000", "--pause", "0"];
		const { stderr } = await cli("listing-search.ts", args, api.baseUrl, dir.path);
		assert.match(stderr, /5 for-sale listings in Amsterdam .*; 2 credits used/);
		const csv = await readFile(join(dir.path, "listings.csv"), "utf8");
		assert.equal(csv.trim().split("\r\n").length, 6);
		const saved = JSON.parse(await readFile(join(dir.path, "listings.json"), "utf8"));
		assert.deepEqual([saved.pages, saved.moreAvailable, saved.listings.length], [2, false, 5]);
		assert.deepEqual(saved.search.filters, { maxPriceCents: "50000000" });
	});

	it("listing-search says when more listings match", async () => {
		await using api = await mockApi([
			{ body: fixture("places-search") },
			{ body: fixture("listings-page-1") },
		]);
		await using dir = await tempDir();
		const args = ["Amsterdam", "--max-pages", "1", "--out", "newest"];
		const { stderr } = await cli("listing-search.ts", args, api.baseUrl, dir.path);
		assert.match(stderr, /More listings match: these are the newest 3/);
		const saved = JSON.parse(await readFile(join(dir.path, "newest.json"), "utf8"));
		assert.equal(saved.moreAvailable, true);
	});

	it("listing-search rejects a price range upside down", async () => {
		await assert.rejects(
			cli(
				"listing-search.ts",
				["Utrecht", "--min-price", "2000", "--max-price", "1000"],
				"http://127.0.0.1:9",
			),
			{ code: 2, stderr: /--min-price is above --max-price/ },
		);
	});

	it("place-figures prints CSV and the credits it used", async () => {
		await using api = await mockApi([{ body: fixture("place-insights") }]);
		const { stdout, stderr } = await cli(
			"place-figures.ts",
			["neighborhood:langestraat-e-o-jtvr6xz675kh"],
			api.baseUrl,
		);
		assert.ok(stdout.startsWith("place_type,place_slug,place,cbs_code,metric,"));
		assert.match(stderr, /for 1 place; 2 credits used/);
	});

	it("sale-estimate prints JSON and says it is not an appraisal", async () => {
		await using api = await mockApi([{ body: fixture("sale-valuation") }]);
		const { stdout, stderr } = await cli(
			"sale-estimate.ts",
			["1015CC", "999", "--addition", "2"],
			api.baseUrl,
		);
		const output = JSON.parse(stdout);
		assert.equal(output.estimate.ranges[0].pointEur, 430000);
		assert.match(output.estimate.notice, /not an appraisal \(taxatie\)/);
		assert.match(stderr, /not an appraisal \(taxatie\)/);
	});

	it("exits 2 with usage on missing arguments", async () => {
		await assert.rejects(cli("address-check.ts", [], "http://127.0.0.1:9"), { code: 2 });
	});

	it("rejects a page cap that is fractional or infinite", async () => {
		for (const maxPages of ["2.5", "Infinity"]) {
			await assert.rejects(
				cli("supply-count.ts", ["Amsterdam", "--max-pages", maxPages], "http://127.0.0.1:9"),
				{ code: 2 },
			);
		}
	});
});
