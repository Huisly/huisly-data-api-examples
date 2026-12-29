/**
 * Search the open listings of one municipality and save them as CSV and JSON. Filter on rent or
 * sale, price and property type. The API returns the newest listings first, so a run that stops at
 * `--max-pages` still holds the newest matches.
 *
 *   node src/listing-search.ts Utrecht --type for-rent --max-price 2000 --property-type apartment
 *
 * Writes `listings.csv` (one row per listing, for a spreadsheet) and `listings.json` (every field
 * the API sends). `--out NAME` changes the file names.
 *
 * Costs: the place search is free; the listing search costs 1 credit per page of up to 50
 * listings. `--max-pages` (default 5) caps what a run spends. Pages are read one at a time, with a
 * pause between them, and the client waits out a 429 as `Retry-After` asks.
 * Reference: https://docs.huisly.nl/#tag/listings/POST/data/v1/listings/search
 */
import { statSync } from "node:fs";
import { writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import { setTimeout as sleep } from "node:timers/promises";
import { parseArgs } from "node:util";
import { clientFromEnv, type HuislyClient } from "./client.ts";
import { csvField, findMunicipality } from "./supply-count.ts";
import {
	type Listing,
	type ListingType,
	type PlaceReference,
	PROPERTY_TYPES,
	type PropertyType,
	type SearchListingsResponse,
} from "./types.ts";

const PAGE_SIZE = 50;

export interface ListingSearch {
	listingType: ListingType;
	places: { type: "municipality"; slug: string }[];
	limit: number;
	include?: "descriptions";
	offeredOn?: "funda" | "pararius";
	listedWithinDays?: number;
	filters?: {
		onlyAuctions?: boolean;
		excludeAuctions?: boolean;
		excludeShortStay?: boolean;
		propertyTypes?: PropertyType[];
		minPriceCents?: string;
		maxPriceCents?: string;
	};
}

export interface SearchOptions {
	descriptions?: boolean;
	onlyAuctions?: boolean;
	excludeAuctions?: boolean;
	excludeShortStay?: boolean;
	offeredOn?: "funda" | "pararius";
	listedWithinDays?: number;
	propertyTypes?: readonly PropertyType[];
	/** Whole euros; the monthly rent for rentals. */
	minPriceEur?: number;
	maxPriceEur?: number;
}

export interface SearchResult {
	/** The request body, without the cursor. */
	search: ListingSearch;
	/** Newest first, as the API sends them. */
	listings: Listing[];
	/** One credit each. */
	pages: number;
	/** True when the page cap stopped the run before the last page. */
	moreAvailable: boolean;
}

/** The request body. Prices go to the API in euro cents, as strings. */
export function buildSearch(
	municipality: PlaceReference,
	listingType: ListingType,
	options: SearchOptions = {},
): ListingSearch {
	const filters: NonNullable<ListingSearch["filters"]> = {};
	if (options.onlyAuctions) filters.onlyAuctions = true;
	if (options.excludeAuctions) filters.excludeAuctions = true;
	if (options.excludeShortStay) filters.excludeShortStay = true;
	if (options.propertyTypes?.length) filters.propertyTypes = [...new Set(options.propertyTypes)];
	if (options.minPriceEur !== undefined) filters.minPriceCents = String(BigInt(options.minPriceEur) * 100n);
	if (options.maxPriceEur !== undefined) filters.maxPriceCents = String(BigInt(options.maxPriceEur) * 100n);
	return {
		listingType,
		places: [{ type: "municipality", slug: municipality.slug }],
		limit: PAGE_SIZE,
		...(options.descriptions ? { include: "descriptions" as const } : {}),
		...(options.offeredOn === undefined ? {} : { offeredOn: options.offeredOn }),
		...(options.listedWithinDays === undefined ? {} : { listedWithinDays: options.listedWithinDays }),
		...(Object.keys(filters).length > 0 ? { filters } : {}),
	};
}

/** Follow `nextCursor` page by page, at most `maxPages` pages. */
export async function searchListings(
	client: HuislyClient,
	search: ListingSearch,
	maxPages: number,
	pauseSeconds = 1,
	wait: (milliseconds: number) => Promise<unknown> = sleep,
): Promise<SearchResult> {
	if (!Number.isSafeInteger(maxPages) || maxPages < 1) {
		throw new RangeError("maxPages must be a whole number of at least 1");
	}
	const listings: Listing[] = [];
	let cursor: string | null = null;
	let pages = 0;
	for (;;) {
		if (pages > 0) await wait(pauseSeconds * 1000);
		const body = cursor === null ? search : { ...search, cursor };
		const page: SearchListingsResponse = await client.post("/data/v1/listings/search", body);
		pages++;
		listings.push(...page.data);
		cursor = page.pagination.nextCursor;
		if (cursor === null || pages >= maxPages) {
			return { search, listings, pages, moreAvailable: cursor !== null };
		}
	}
}

/** "42500000" -> "425000", "145050" -> "1450.50". Whole-number maths, no float rounding. */
export function euros(cents: string | null): string {
	if (cents === null) return "";
	const value = BigInt(cents);
	const rest = value % 100n;
	return rest === 0n ? String(value / 100n) : `${value / 100n}.${String(rest).padStart(2, "0")}`;
}

/** "Keizersgracht 999-2", or as much of it as the listing has. */
export function streetAddress(listing: Listing): string {
	const number = [
		listing.houseNumber ?? "",
		listing.houseLetter ?? "",
		listing.houseNumberAddition ? `-${listing.houseNumberAddition}` : "",
	].join("");
	return `${listing.location.publicSpace?.displayName ?? ""} ${number}`.replace(/\s+/g, " ").trim();
}

const COLUMNS = [
	"listed_at",
	"listing_type",
	"property_type",
	"state",
	"price_eur",
	"living_area_m2",
	"bedrooms",
	"rooms",
	"energy_label",
	"address",
	"postal_code",
	"locality",
	"district",
	"neighborhood",
	"property_slug",
	"listing_id",
	"source_url",
] as const;

export function toCsv(listings: readonly Listing[]): string {
	const lines = listings.map((listing) => {
		const { location } = listing;
		return [
			listing.listedAt,
			listing.listingType,
			listing.propertyType,
			listing.state,
			euros(listing.priceCents),
			listing.livingAreaM2,
			listing.bedrooms,
			listing.rooms,
			listing.energyLabel,
			streetAddress(listing),
			location.postalCode?.displayName,
			location.locality?.displayName,
			location.district?.displayName,
			location.neighborhood?.displayName,
			listing.propertySlug,
			listing.id,
			listing.sources[0]?.url,
		]
			.map((value) => csvField(value === null || value === undefined ? "" : String(value)))
			.join(",");
	});
	return `${[COLUMNS.join(","), ...lines].join("\r\n")}\r\n`;
}

/** The same document the Python example writes, field for field. */
export function toJson(result: SearchResult, municipality: PlaceReference, searchedAt: string): string {
	const document = {
		searchedAt,
		municipality: { slug: municipality.slug, displayName: municipality.displayName },
		search: result.search,
		pages: result.pages,
		moreAvailable: result.moreAvailable,
		listings: result.listings,
	};
	return `${JSON.stringify(document, null, 2)}\n`;
}

const USAGE =
	"Usage: node src/listing-search.ts <municipality> [--type for-rent|for-sale] [--offered-on funda|pararius] [--property-type apartment]... " +
	"[--min-price 1000] [--max-price 2000] [--max-pages 5] [--pause 1] [--out listings]";

function isPropertyType(value: string): value is PropertyType {
	return (PROPERTY_TYPES as readonly string[]).includes(value);
}

/** Whole euros from the command line: a number, undefined when not given, null when malformed. */
function wholeEuros(text: string | undefined): number | undefined | null {
	if (text === undefined) return undefined;
	return /^\d{1,15}$/.test(text) ? Number(text) : null;
}

async function main(): Promise<void> {
	const { positionals, values } = parseArgs({
		allowPositionals: true,
		options: {
			type: { type: "string", default: "for-rent" },
			"property-type": { type: "string", multiple: true, default: [] },
			"min-price": { type: "string" },
			"max-price": { type: "string" },
			descriptions: { type: "boolean" },
			"only-auctions": { type: "boolean" },
			"exclude-auctions": { type: "boolean" },
			"exclude-short-stay": { type: "boolean" },
			"offered-on": { type: "string" },
			"listed-within-days": { type: "string" },
			"max-pages": { type: "string", default: "5" },
			pause: { type: "string", default: "1" },
			out: { type: "string", default: "listings" },
		},
	});
	const [name, ...extra] = positionals;
	const listingType = values.type;
	const propertyTypes = values["property-type"];
	const minPriceEur = wholeEuros(values["min-price"]);
	const maxPriceEur = wholeEuros(values["max-price"]);
	const maxPages = Number(values["max-pages"]);
	const pauseSeconds = Number(values.pause);

	const usageError = (problem: string) => {
		console.error(`${problem}\n${USAGE}`);
		process.exitCode = 2;
	};
	if (name === undefined || extra.length > 0) return usageError("Name one municipality.");
	if (listingType !== "for-rent" && listingType !== "for-sale") {
		return usageError("--type is for-rent or for-sale.");
	}
	if (!propertyTypes.every(isPropertyType)) {
		return usageError(`--property-type is one of ${PROPERTY_TYPES.join(", ")}.`);
	}
	if (minPriceEur === null || maxPriceEur === null) {
		return usageError("Prices are whole euros, such as 1500.");
	}
	if (minPriceEur !== undefined && maxPriceEur !== undefined && minPriceEur > maxPriceEur) {
		return usageError("--min-price is above --max-price.");
	}
	if (!Number.isSafeInteger(maxPages) || maxPages < 1) return usageError("--max-pages must be at least 1.");
	if (!(pauseSeconds >= 0 && pauseSeconds <= 60)) {
		return usageError("--pause must be between 0 and 60 seconds.");
	}

	const outDir = dirname(`${values.out}.csv`);
	if (!statSync(outDir, { throwIfNoEntry: false })?.isDirectory()) {
		return usageError(`--out: no directory ${outDir}`);
	}

	const offeredOn = values["offered-on"];
	if (offeredOn !== undefined && offeredOn !== "funda" && offeredOn !== "pararius")
		return usageError("--offered-on is funda or pararius.");
	const days = values["listed-within-days"] === undefined ? undefined : Number(values["listed-within-days"]);
	if (days !== undefined && (!Number.isInteger(days) || days < 1 || days > 365))
		return usageError("--listed-within-days must be 1 to 365.");
	const client = clientFromEnv();
	const municipality = await findMunicipality(client, name);
	const search = buildSearch(municipality, listingType, {
		descriptions: !!values.descriptions,
		onlyAuctions: !!values["only-auctions"],
		excludeAuctions: !!values["exclude-auctions"],
		excludeShortStay: !!values["exclude-short-stay"],
		...(offeredOn === undefined ? {} : { offeredOn }),
		...(days === undefined ? {} : { listedWithinDays: days }),
		propertyTypes,
		...(minPriceEur === undefined ? {} : { minPriceEur }),
		...(maxPriceEur === undefined ? {} : { maxPriceEur }),
	});
	const result = await searchListings(client, search, maxPages, pauseSeconds);
	const searchedAt = `${new Date().toISOString().slice(0, 19)}+00:00`;
	await writeFile(`${values.out}.json`, toJson(result, municipality, searchedAt));
	await writeFile(`${values.out}.csv`, toCsv(result.listings));
	console.error(
		`${result.listings.length} ${listingType} listings in ${municipality.displayName} written to ` +
			`${values.out}.csv and ${values.out}.json; ${result.pages === 1 ? "1 credit" : `${result.pages} credits`} used`,
	);
	if (result.moreAvailable) {
		console.error(
			`More listings match: these are the newest ${result.listings.length}. Raise --max-pages to read further.`,
		);
	}
}

if (import.meta.main) {
	main().catch((error: unknown) => {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	});
}
