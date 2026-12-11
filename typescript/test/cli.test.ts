import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { describe, it } from "node:test";
import { promisify } from "node:util";
import { fixture, mockApi } from "./helpers.ts";

const run = promisify(execFile);

function cli(script: string, args: string[], baseUrl: string) {
	return run(process.execPath, [new URL(`../src/${script}`, import.meta.url).pathname, ...args], {
		env: { PATH: process.env["PATH"], HUISLY_API_KEY: "huis_live_test", HUISLY_API_BASE_URL: baseUrl },
	});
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
