/**
 * A sale-price estimate for a Dutch home, from its postal code and house number.
 *
 * This is a model estimate, not an appraisal (taxatie): an indicative range a statistical model
 * computes from public data (WOZ values, published sales, asking prices nearby). Nobody visited
 * the home. Do not present it as a valuation report, and do not use it where a lender, a court or
 * the tax office asks for a taxatie by a registered appraiser.
 *
 *   node src/sale-estimate.ts 1015CC 999 --addition 2
 *
 * An estimate costs 3 credits (beta). An unknown or ambiguous address, and a home the model cannot
 * value, are free; the answer says which.
 * Reference: https://docs.huisly.nl/#tag/valuations/GET/data/v1/valuations/lookup
 */
import { parseArgs } from "node:util";
import { type AddressQuery, formatAddress, normalizePostalCode } from "./address-check.ts";
import { clientFromEnv, HuislyApiError, type HuislyClient } from "./client.ts";
import type { AmbiguousAddressCandidate, SaleValuation } from "./types.ts";

export const NOTICE =
	"Model estimate, not an appraisal (taxatie): an indicative range computed from public data, " +
	"without a visit to the home. Not a valuation report.";

const GROUND_LEASE_NOTES: Record<string, string | null> = {
	own_land: null,
	assumed_bought_off: "Assumes any ground lease (erfpacht) is bought off.",
	ongoing:
		"The home has a ground lease (erfpacht) that is not bought off; " +
		"the range assumes it is, and the canon is not deducted.",
};
const HOUSE_NUMBER = /^[1-9][0-9]{0,4}$/;

export interface Range {
	/** The area assumed: registered_area (BAG), advertised_area or completed_unit. */
	basis: string;
	areaM2: number;
	lowEur: number;
	highEur: number;
	/** The model's central estimate, inside the range. */
	pointEur: number;
	/** A narrower range, aimed at half of the tested sales. */
	likelyLowEur: number | null;
	likelyHighEur: number | null;
}

export interface Estimate {
	address: string;
	asOf: string;
	method: string;
	ranges: Range[];
	askingPriceEur: number | null;
	/** below, within, above or conditional */
	askingPriceVsRange: string | null;
	groundLease: string;
	groundLeaseNote: string | null;
	/** Recent sales held out from fitting the model. */
	testedSales: number;
	/** Compare with `targetShare`. */
	shareOfTestedSalesInRange: number;
	targetShare: number;
	/** Aimed at 0.5. */
	shareOfTestedSalesInLikelyRange: number | null;
	homesForSaleNearby: number;
	sources: string[];
	notice: string;
}

export type SaleEstimateResult =
	| { status: "estimate"; estimate: Estimate }
	| { status: "ambiguous"; candidates: AmbiguousAddressCandidate[] }
	| { status: "unknown_address" }
	/** The model has no estimate for this home, for example one outside its coverage. */
	| { status: "valuation_unavailable" };

export async function estimateSale(client: HuislyClient, query: AddressQuery): Promise<SaleEstimateResult> {
	const houseNumber = query.houseNumber.trim();
	if (!HOUSE_NUMBER.test(houseNumber)) {
		throw new RangeError(`Not a house number: "${query.houseNumber}"`);
	}
	try {
		const valuation = await client.get<SaleValuation>("/data/v1/valuations/lookup", {
			postalCode: normalizePostalCode(query.postalCode),
			houseNumber,
			houseLetter: query.houseLetter?.trim() || undefined,
			houseNumberAddition: query.houseNumberAddition?.trim() || undefined,
		});
		return { status: "estimate", estimate: summarize(valuation) };
	} catch (error) {
		if (error instanceof HuislyApiError) {
			if (error.code === "ambiguous_address") {
				const { candidates } = error.details as { candidates: AmbiguousAddressCandidate[] };
				return { status: "ambiguous", candidates };
			}
			if (error.code === "unknown_address" || error.code === "valuation_unavailable") {
				return { status: error.code };
			}
		}
		throw error;
	}
}

/** Euro cents as a string -> whole euros, rounded half up. */
function eur(cents: string): number {
	return Number((BigInt(cents) + 50n) / 100n);
}

function eurOrNull(cents: string | null): number | null {
	return cents === null ? null : eur(cents);
}

export function summarize(valuation: SaleValuation): Estimate {
	const { evidence } = valuation;
	return {
		address: valuation.property ? formatAddress(valuation.property) : "",
		asOf: valuation.asOf,
		method: valuation.method,
		ranges: valuation.scenarios.map((s) => ({
			basis: s.basis,
			areaM2: s.areaM2,
			lowEur: eur(s.lowCents),
			highEur: eur(s.highCents),
			pointEur: eur(s.pointCents),
			likelyLowEur: eurOrNull(s.likelyLowCents),
			likelyHighEur: eurOrNull(s.likelyHighCents),
		})),
		askingPriceEur: eurOrNull(valuation.askingPriceCents),
		askingPriceVsRange: valuation.badge,
		groundLease: valuation.groundLease,
		groundLeaseNote:
			valuation.groundLease in GROUND_LEASE_NOTES
				? (GROUND_LEASE_NOTES[valuation.groundLease] ?? null)
				: `Ground lease: ${valuation.groundLease}`,
		testedSales: evidence.testedSales,
		shareOfTestedSalesInRange: evidence.coverage,
		targetShare: evidence.targetCoverage,
		shareOfTestedSalesInLikelyRange: evidence.likelyCoverage,
		homesForSaleNearby: valuation.comparables.total,
		sources: valuation.sources.map((s) => `${s.label} (${s.license})`),
		notice: NOTICE,
	};
}

async function main(): Promise<void> {
	const { positionals, values } = parseArgs({
		allowPositionals: true,
		options: { letter: { type: "string" }, addition: { type: "string" } },
	});
	const [postalCode, houseNumber, ...extra] = positionals;
	if (postalCode === undefined || houseNumber === undefined || extra.length > 0) {
		console.error(
			"Usage: node src/sale-estimate.ts <postal code> <house number> [--letter A] [--addition 2]",
		);
		process.exitCode = 2;
		return;
	}
	const result = await estimateSale(clientFromEnv(), {
		postalCode,
		houseNumber,
		...(values.letter === undefined ? {} : { houseLetter: values.letter }),
		...(values.addition === undefined ? {} : { houseNumberAddition: values.addition }),
	});
	console.log(JSON.stringify(result, null, 2));
	if (result.status === "estimate") console.error(NOTICE);
	else process.exitCode = 1;
}

if (import.meta.main) {
	main().catch((error: unknown) => {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	});
}
