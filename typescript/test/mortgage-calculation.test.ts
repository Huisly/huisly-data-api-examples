import assert from "node:assert/strict";
import { it } from "node:test";
import { createClient, HuislyApiError } from "../src/client.ts";
import { calculate } from "../src/mortgage-calculation.ts";
import { ajv, fixture, mockApi, specSchema } from "./helpers.ts";

it("sends whole euros and gives euros back", async () => {
	await using api = await mockApi([{ body: fixture("mortgage-calculation") }]);
	const result = await calculate(createClient({ apiKey: "k", baseUrl: api.baseUrl }), {
		priceEuros: 425_000,
		nominalRatePercent: 4.2,
		fixedYears: 10,
		incomesEuros: [54_000, 38_000],
		ownMoneyEuros: 40_000,
	});
	const sent = api.requests[0];
	assert.equal(sent?.method, "POST");
	assert.equal(sent?.url.pathname, "/data/v1/mortgages/calculate");
	assert.deepEqual(sent?.body, {
		priceEuros: 425_000,
		nominalRatePercent: 4.2,
		fixedYears: 10,
		buyers: [{ incomeEuros: 54_000 }, { incomeEuros: 38_000 }],
		ownMoneyEuros: 40_000,
	});
	const validate = specSchema("CalculateMortgageRequest");
	assert.ok(validate(sent?.body), ajv.errorsText(validate.errors));
	const { notice, ...amounts } = result;
	assert.deepEqual(amounts, {
		status: "fits",
		rulesYear: 2027,
		priceEur: 425_000,
		loanEur: 399_000,
		maximumLoanEur: 428_000,
		monthlyPaymentEur: 1951,
		ownMoneyNeededEur: 14_000,
		ownMoneyShortEur: 0,
	});
	assert.ok(notice.length > 0);
});

it("leaves out what was not given, and passes on a refusal", async () => {
	await using api = await mockApi([{ status: 400, body: fixture("error-mortgage-request") }]);
	await assert.rejects(
		calculate(createClient({ apiKey: "k", baseUrl: api.baseUrl }), {
			nominalRatePercent: 4.2,
			fixedYears: 10,
			incomesEuros: [],
		}),
		(error) => error instanceof HuislyApiError && error.code === "validation_failed",
	);
	assert.deepEqual(api.requests[0]?.body, { nominalRatePercent: 4.2, fixedYears: 10 });
});
