/**
 * The nominal mortgage rates lenders ask now, for one fixed period and one size of loan, as CSV.
 *
 *   node src/mortgage-rates.ts --years 10 --loan nhg
 *   node src/mortgage-rates.ts --years 20 --loan 90   # a loan of 90% of the home's value
 *
 * One request returns every lender and every rate, for 1 credit; the choice is made here. The rows
 * are by lender name: the order is no advice, and a nominal rate is not the APR (JKP).
 * Reference: https://docs.huisly.nl/#tag/mortgages/GET/data/v1/mortgage-rates
 */
import { parseArgs } from "node:util";
import { clientFromEnv, type HuislyClient } from "./client.ts";
import { csvField } from "./supply-count.ts";
import type { MortgageRates } from "./types.ts";

export const COLUMNS = [
	"lender",
	"product",
	"energy_labels",
	"nominal_rate_percent",
	"list_date",
	"last_read_at",
	"source_url",
] as const;

/** With the National Mortgage Guarantee (NHG), or the loan in percent of the home's value. */
export type Loan = "nhg" | number;

export function getRates(client: HuislyClient): Promise<MortgageRates> {
	return client.get("/data/v1/mortgage-rates");
}

/** The rates of an annuity loan for a fixed period in years. Lists that no longer count are left out. */
export function toRows(answer: MortgageRates, years: number, loan: Loan, now = new Date()): string[][] {
	const rows: string[][] = [];
	for (const lender of answer.lenders) {
		for (const list of lender.lists) {
			// Never show a list after `countsUntil`: ask again instead.
			if (new Date(list.countsUntil) < now || !list.repayments.includes("annuity")) continue;
			for (const { period, loanClass, nominalRatePercent } of list.rates) {
				if (period.kind !== "fixed" || period.fromYears === null || period.toYears === null) continue;
				if (years < period.fromYears || years > period.toYears) continue;
				const fits =
					loan === "nhg"
						? loanClass.nhg
						: !loanClass.nhg &&
							loan > (loanClass.abovePercent ?? 0) &&
							loan <= (loanClass.upToPercent ?? Number.POSITIVE_INFINITY);
				if (!fits) continue;
				rows.push([
					lender.name,
					// A condition can stand in the name, such as "only for existing homes": show it.
					list.productName,
					list.energyLabels ?? "",
					nominalRatePercent.toFixed(2),
					list.listDate ?? "",
					list.lastReadAt,
					// Null when the lender allows no link: then name the lender only.
					lender.sourceUrl ?? "",
				]);
			}
		}
	}
	return rows;
}

export function toCsv(rows: readonly string[][]): string {
	return [COLUMNS, ...rows].map((row) => `${row.map(csvField).join(",")}\r\n`).join("");
}

async function main(): Promise<void> {
	const { values } = parseArgs({
		options: { years: { type: "string", default: "10" }, loan: { type: "string", default: "nhg" } },
	});
	const years = Number(values.years);
	const loan: Loan = values.loan === "nhg" ? "nhg" : Number(values.loan);
	if (!Number.isInteger(years) || years < 1 || years > 30 || (loan !== "nhg" && !(loan > 0))) {
		console.error("Usage: node src/mortgage-rates.ts [--years 1-30] [--loan nhg|<percent of the value>]");
		process.exitCode = 2;
		return;
	}
	const answer = await getRates(clientFromEnv());
	const rows = toRows(answer, years, loan);
	process.stdout.write(toCsv(rows));
	console.error(
		`${rows.length} rates; the API has rates of ${answer.lendersShown} of ${answer.lendersKnown} lenders. ` +
			"Nominal rates, not the APR (JKP), and not advice.",
	);
}

if (import.meta.main) {
	main().catch((error: unknown) => {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	});
}
