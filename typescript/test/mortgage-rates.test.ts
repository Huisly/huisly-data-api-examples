import assert from "node:assert/strict";
import { it } from "node:test";
import { createClient } from "../src/client.ts";
import { getRates, type Loan, toCsv, toRows } from "../src/mortgage-rates.ts";
import type { MortgageRates } from "../src/types.ts";
import { fixture, mockApi } from "./helpers.ts";

const answer = fixture<MortgageRates>("mortgage-rates");
const NOW = new Date("2027-01-04T12:00:00Z");
const rates = (years: number, loan: Loan, now = NOW) =>
	toRows(answer, years, loan, now).map((row) => [row[0], row[2], row[3], row[6]]);

it("asks for everything once, without a query", async () => {
	await using api = await mockApi([{ body: answer }]);
	assert.deepEqual(await getRates(createClient({ apiKey: "k", baseUrl: api.baseUrl })), answer);
	assert.equal(api.requests[0]?.method, "GET");
	assert.equal(api.requests[0]?.url.pathname, "/data/v1/mortgage-rates");
	assert.equal(api.requests[0]?.url.search, "");
});

it("keeps annuity rates of lists that count, and gives no link where there is none", () => {
	const link = "https://www.example.com/hypotheekrente";
	assert.deepEqual(rates(10, "nhg"), [
		["Voorbeeldbank", "", "3.79", link],
		["Zonder Link Hypotheken", "A-A++++", "3.79", ""],
	]);
	assert.deepEqual(rates(10, 90), [
		["Voorbeeldbank", "", "4.12", link],
		["Zonder Link Hypotheken", "A-A++++", "3.90", ""],
	]);
});

it("puts a loan in the class above its lower bound, up to and including its upper bound", () => {
	assert.equal(rates(10, 80).length, 0);
	assert.equal(rates(10, 80.5).length, 2);
	assert.equal(rates(10, 90.5).length, 0);
	assert.equal(rates(20, 90).length, 0);
});

it("gives nothing once the lists no longer count", () => {
	assert.equal(rates(10, 90, new Date("2027-01-05T10:12:31Z")).length, 2);
	assert.equal(rates(10, 90, new Date("2027-01-05T10:12:32Z")).length, 0);
});

it("writes CSV", () => {
	const lines = toCsv(toRows(answer, 10, 90, NOW)).split("\r\n");
	assert.equal(
		lines[0],
		"lender,product,energy_labels,nominal_rate_percent,list_date,last_read_at,source_url",
	);
	assert.equal(lines[2], "Zonder Link Hypotheken,Basis Hypotheek,A-A++++,3.90,,2027-01-04T08:12:31.000Z,");
});
