/**
 * Count the open listings Huisly holds per wijk (CBS district) of one or more municipalities, as
 * CSV. Run it on a schedule (weekly, say) and keep the files to follow advertised supply over time.
 *
 *   node src/supply-count.ts Utrecht Amersfoort --type for-rent --out supply.csv
 *
 * Costs: the place search is free; the listing search costs 1 credit per page of up to 50
 * listings, so a municipality with 1,200 open rentals costs 24 credits. `--max-pages` stops a
 * run before it spends more than you expect, and then writes nothing.
 *
 * What the numbers are: the listings open on Huisly when the run reaches them, for the
 * municipalities asked. Not a count of every home on the market, and two listings of one home
 * (two agencies, say) count twice under `listings` and once under `properties`.
 * Reference: https://docs.huisly.nl/#tag/listings/POST/data/v1/listings/search
 */
import { writeFile } from "node:fs/promises";
import { parseArgs } from "node:util";
import { clientFromEnv, type HuislyClient } from "./client.ts";
import type {
	FoundPlace,
	ListingType,
	PlaceReference,
	SearchListingsResponse,
	SearchPlacesResponse,
} from "./types.ts";

const PAGE_SIZE = 50;
const MAX_PLACES_PER_SEARCH = 10;
const UNKNOWN_DISTRICT: PlaceReference = { slug: "", displayName: "(unknown)" };

export interface SupplyRow {
	listingType: ListingType;
	municipality: PlaceReference;
	district: PlaceReference;
	listings: number;
	properties: number;
}

export interface SupplyCount {
	rows: SupplyRow[];
	creditsUsed: number;
}

export class PageLimitError extends Error {
	override readonly name = "PageLimitError";
}

/** The municipality a name stands for, from the free place search. Exact names only. */
export async function findMunicipality(client: HuislyClient, name: string): Promise<FoundPlace> {
	const { data } = await client.get<SearchPlacesResponse>("/data/v1/places/search", { q: name });
	const wanted = name.trim().toLocaleLowerCase("nl");
	const match = data.find(
		(place) => place.type === "municipality" && place.displayName.toLocaleLowerCase("nl") === wanted,
	);
	if (match === undefined) {
		const seen = data.map((place) => `${place.displayName} (${place.type})`).join(", ") || "nothing";
		throw new Error(`No municipality named "${name}"; the place search found ${seen}`);
	}
	return match;
}

export async function countSupply(
	client: HuislyClient,
	municipalities: readonly PlaceReference[],
	listingType: ListingType,
	maxPages: number,
): Promise<SupplyCount> {
	// slug of municipality -> slug of district -> listing ids and property slugs
	const tally = new Map<
		string,
		Map<string, { district: PlaceReference; ids: Set<string>; homes: Set<string> }>
	>();
	const names = new Map(municipalities.map((place) => [place.slug, place]));
	let pages = 0;

	for (let start = 0; start < municipalities.length; start += MAX_PLACES_PER_SEARCH) {
		const places = municipalities
			.slice(start, start + MAX_PLACES_PER_SEARCH)
			.map(({ slug }) => ({ type: "municipality", slug }));
		let cursor: string | undefined;
		do {
			if (pages >= maxPages) {
				throw new PageLimitError(
					`Stopped at --max-pages ${maxPages} (${maxPages} credits) before the last page; nothing written`,
				);
			}
			const page = await client.post<SearchListingsResponse>("/data/v1/listings/search", {
				listingType,
				places,
				limit: PAGE_SIZE,
				...(cursor === undefined ? {} : { cursor }),
			});
			pages++;
			for (const listing of page.data) {
				const municipality = listing.location.municipality;
				if (municipality === null) continue;
				if (!names.has(municipality.slug)) names.set(municipality.slug, municipality);
				const district = listing.location.district ?? UNKNOWN_DISTRICT;
				const districts = tally.get(municipality.slug) ?? new Map();
				tally.set(municipality.slug, districts);
				const cell = districts.get(district.slug) ?? { district, ids: new Set(), homes: new Set() };
				districts.set(district.slug, cell);
				cell.ids.add(listing.id);
				cell.homes.add(listing.propertySlug ?? `listing:${listing.id}`);
			}
			cursor = page.pagination.nextCursor ?? undefined;
		} while (cursor !== undefined);
	}

	const rows: SupplyRow[] = [];
	for (const [municipalitySlug, districts] of tally) {
		const municipality = names.get(municipalitySlug) as PlaceReference;
		for (const { district, ids, homes } of districts.values()) {
			rows.push({ listingType, municipality, district, listings: ids.size, properties: homes.size });
		}
	}
	rows.sort(
		(a, b) =>
			a.municipality.displayName.localeCompare(b.municipality.displayName, "nl") ||
			a.district.displayName.localeCompare(b.district.displayName, "nl"),
	);
	return { rows, creditsUsed: pages };
}

const COLUMNS = [
	"counted_on",
	"listing_type",
	"municipality_slug",
	"municipality",
	"district_slug",
	"district",
	"listings",
	"properties",
] as const;

export function toCsv(rows: readonly SupplyRow[], countedOn: string): string {
	const lines = rows.map((row) =>
		[
			countedOn,
			row.listingType,
			row.municipality.slug,
			row.municipality.displayName,
			row.district.slug,
			row.district.displayName,
			String(row.listings),
			String(row.properties),
		]
			.map(csvField)
			.join(","),
	);
	return `${[COLUMNS.join(","), ...lines].join("\r\n")}\r\n`;
}

/**
 * RFC 4180 quoting, and a leading quote mark against formula injection in spreadsheets. Looks past
 * leading spaces, which some spreadsheets trim before they parse a cell.
 */
export function csvField(value: string): string {
	const first = value.replace(/^ +/, "").slice(0, 1).normalize("NFKC");
	const safe = /^[=+\-@\t\r\n]/.test(first) ? `'${value}` : value;
	return /[",\r\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
}

async function main(): Promise<void> {
	const { positionals, values } = parseArgs({
		allowPositionals: true,
		options: {
			type: { type: "string", default: "for-rent" },
			"max-pages": { type: "string", default: "40" },
			out: { type: "string" },
		},
	});
	const listingType = values.type;
	const maxPages = Number(values["max-pages"]);
	if (
		positionals.length === 0 ||
		(listingType !== "for-rent" && listingType !== "for-sale") ||
		!Number.isSafeInteger(maxPages) ||
		maxPages < 1
	) {
		console.error(
			"Usage: node src/supply-count.ts <municipality>... [--type for-rent|for-sale] [--max-pages 40] [--out file.csv]",
		);
		process.exitCode = 2;
		return;
	}
	const client = clientFromEnv();
	const municipalities: FoundPlace[] = [];
	for (const name of positionals) municipalities.push(await findMunicipality(client, name));

	const { rows, creditsUsed } = await countSupply(client, municipalities, listingType, maxPages);
	const csv = toCsv(rows, new Date().toISOString().slice(0, 10));
	if (values.out === undefined) process.stdout.write(csv);
	else await writeFile(values.out, csv);
	const total = rows.reduce((sum, row) => sum + row.listings, 0);
	console.error(`${total} ${listingType} listings in ${rows.length} districts; ${creditsUsed} credits used`);
}

if (import.meta.main) {
	main().catch((error: unknown) => {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	});
}
