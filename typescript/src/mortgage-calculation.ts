/**
 * What a home costs a month and how much own money it takes, by this year's Dutch lending norms.
 *
 *   node src/mortgage-calculation.ts --price 425000 --rate 4.2 --income 54000 --income 38000 \
 *     --own-money 40000
 *
 * Leave out --price and the API picks a price from the income and own money. You choose the nominal
 * rate: the API fills in none. A calculation costs 1 credit. It is information, not advice: show its `notice`.
 * Reference: https://docs.huisly.nl/#tag/mortgages/POST/data/v1/mortgages/calculate
 */
import { parseArgs } from "node:util";
import { clientFromEnv, type HuislyClient } from "./client.ts";
import type { MortgageCalculation } from "./types.ts";

export interface MortgageQuestion {
	/** Whole euros, as every amount you send. */
	priceEuros?: number;
	nominalRatePercent: number;
	fixedYears: number;
	/** Gross yearly income of one or two buyers. */
	incomesEuros: number[];
	ownMoneyEuros?: number;
}

export interface MortgageSummary {
	/** fits, short, own-money-open or income-not-judged */
	status: string;
	rulesYear: number;
	priceEur: number;
	loanEur: number;
	/** The most the norms allow for the income, or null when no income was judged. */
	maximumLoanEur: number | null;
	/** Gross, in the first month. */
	monthlyPaymentEur: number;
	ownMoneyNeededEur: number;
	ownMoneyShortEur: number;
	notice: string;
}

export async function calculate(client: HuislyClient, question: MortgageQuestion): Promise<MortgageSummary> {
	const { incomesEuros, ...rest } = question;
	const answer = await client.post<MortgageCalculation>("/data/v1/mortgages/calculate", {
		...rest,
		...(incomesEuros.length > 0 ? { buyers: incomesEuros.map((incomeEuros) => ({ incomeEuros })) } : {}),
	});
	return {
		status: answer.status,
		rulesYear: answer.rulesYear,
		priceEur: eur(answer.priceCents),
		loanEur: eur(answer.loanCents),
		maximumLoanEur: answer.maximumLoanCents === null ? null : eur(answer.maximumLoanCents),
		monthlyPaymentEur: eur(answer.monthlyPaymentCents),
		ownMoneyNeededEur: eur(answer.ownMoneyNeededCents),
		ownMoneyShortEur: eur(answer.ownMoneyShortCents),
		notice: answer.notice.en,
	};
}

/** Amounts come back as euro cents in a string. */
function eur(cents: string): number {
	return Number(cents) / 100;
}

async function main(): Promise<void> {
	const { values } = parseArgs({
		options: {
			price: { type: "string" },
			rate: { type: "string" },
			years: { type: "string", default: "10" },
			income: { type: "string", multiple: true, default: [] },
			"own-money": { type: "string" },
		},
	});
	if (values.rate === undefined || (values.price === undefined && values.income.length === 0)) {
		console.error(
			"Usage: node src/mortgage-calculation.ts --rate 4.2 [--price 425000] [--income 54000 [--income 38000]] " +
				"[--own-money 40000] [--years 10]",
		);
		process.exitCode = 2;
		return;
	}
	const result = await calculate(clientFromEnv(), {
		nominalRatePercent: Number(values.rate),
		fixedYears: Number(values.years),
		incomesEuros: values.income.map(Number),
		...(values.price === undefined ? {} : { priceEuros: Number(values.price) }),
		...(values["own-money"] === undefined ? {} : { ownMoneyEuros: Number(values["own-money"]) }),
	});
	console.log(JSON.stringify(result, null, 2));
}

if (import.meta.main) {
	main().catch((error: unknown) => {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	});
}
