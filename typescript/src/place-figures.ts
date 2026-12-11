/**
 * Neighbourhood figures as CSV: people, homes, WOZ, energy labels, liveability and crime. For
 * research, policy work and investment screening: one row per place per figure, with the same
 * figure for the district, municipality and the Netherlands beside it.
 *
 *   node src/place-figures.ts "Langestraat e.o." Jordaan --out figures.csv
 *
 * Name a municipality, district (wijk) or neighbourhood (buurt). When a name fits several places,
 * the error lists them as `type:slug`; pass that instead of the name.
 *
 * Costs: the place search is free; the figures cost 2 credits per place.
 * Credit the sources when you republish the figures: each row's `source` column names them.
 * Reference: https://docs.huisly.nl/#tag/places/GET/data/v1/places/insights
 */
import { writeFile } from "node:fs/promises";
import { parseArgs } from "node:util";
import { clientFromEnv, type HuislyClient } from "./client.ts";
import { csvField } from "./supply-count.ts";
import type {
	FigurePlaceType,
	FoundPlace,
	PlaceAttribution,
	PlaceInsights,
	SearchPlacesResponse,
} from "./types.ts";

const FIGURE_TYPES: readonly FigurePlaceType[] = ["municipality", "district", "neighborhood"];
const NUMBER = /^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$/;
const SELECTOR = /^(municipality|district|neighborhood):([a-z0-9][a-z0-9-]{0,199})$/;

export interface PlaceSelector {
	type: FigurePlaceType;
	slug: string;
}

function isFigurePlaceType(value: string): value is FigurePlaceType {
	return (FIGURE_TYPES as readonly string[]).includes(value);
}

/** The place a name stands for, or a `type:slug` the caller already has. */
export async function findPlace(
	client: HuislyClient,
	name: string,
	placeType?: FigurePlaceType,
): Promise<PlaceSelector> {
	const selector = SELECTOR.exec(name.trim());
	if (selector?.[1] !== undefined && selector[2] !== undefined && isFigurePlaceType(selector[1])) {
		if (placeType !== undefined && selector[1] !== placeType) {
			throw new Error(`${name} is a ${selector[1]}, not a ${placeType}`);
		}
		return { type: selector[1], slug: selector[2] };
	}
	const { data } = await client.get<SearchPlacesResponse>("/data/v1/places/search", { q: name });
	const wanted = name.trim().toLocaleLowerCase("nl");
	const matches = data.filter(
		(place) =>
			isFigurePlaceType(place.type) &&
			(placeType === undefined || place.type === placeType) &&
			place.displayName.toLocaleLowerCase("nl") === wanted,
	);
	const [only] = matches;
	if (matches.length === 1 && only !== undefined && isFigurePlaceType(only.type)) {
		return { type: only.type, slug: only.slug };
	}
	if (matches.length > 1) {
		const options = matches.map((place) => `${describe(place)} = ${place.type}:${place.slug}`).join(", ");
		throw new Error(`Several places are named "${name}": ${options}. Pass one type:slug`);
	}
	const seen = data.map(describe).join(", ") || "nothing";
	throw new Error(`No municipality, district or neighbourhood named "${name}"; found ${seen}`);
}

function describe(place: FoundPlace): string {
	const where = place.parent ? ` in ${place.parent.displayName}` : "";
	return `${place.displayName} (${place.type}${where})`;
}

export function getFigures(client: HuislyClient, place: PlaceSelector): Promise<PlaceInsights> {
	return client.get<PlaceInsights>("/data/v1/places/insights", { type: place.type, slug: place.slug });
}

/** "Centraal Bureau voor de Statistiek (CBS), CC-BY-4.0 (https://...); ...", the credit to show. */
export function credit(attribution: readonly PlaceAttribution[]): string {
	return attribution.map((a) => `${a.publisher}, ${a.license} (${a.licenseUrl})`).join("; ");
}

const COLUMNS = [
	"place_type",
	"place_slug",
	"place",
	"cbs_code",
	"metric",
	"unit",
	"period_start",
	"period_end",
	"value",
	"district_value",
	"municipality_value",
	"country_value",
	"status",
	"source",
] as const;

type Row = string[];

/** Every figure, then the liveability score, then the newest year of registered crime. */
export function toRows(figures: PlaceInsights): Row[] {
	const place = [figures.type, figures.slug, figures.displayName, figures.cbsCode];
	const source = credit(figures.attribution);
	const rows: Row[] = [];
	const byKey = [...figures.metrics].sort((a, b) => (a.key < b.key ? -1 : a.key > b.key ? 1 : 0));
	for (const metric of byKey) {
		const around = new Map(metric.comparisons.map((c) => [c.place, String(c.value)]));
		rows.push([
			...place,
			metric.key,
			metric.unit,
			metric.latest.period.start,
			metric.latest.period.end,
			String(metric.latest.value),
			around.get("district") ?? "",
			around.get("municipality") ?? "",
			around.get("country") ?? "",
			"",
			source,
		]);
	}
	const { liveability, crime } = figures;
	if (liveability !== null) {
		const year = liveability.measurementYear;
		rows.push([
			...place,
			"liveability.score",
			"score",
			`${year}-01-01`,
			`${year}-12-31`,
			String(liveability.score),
			"",
			"",
			"",
			"",
			source,
		]);
	}
	const newest = crime?.years.reduce((a, b) => (b.year > a.year ? b : a));
	if (crime && newest) {
		const status = newest.status === "final" ? "" : "provisional";
		const categories = [...newest.categories].sort((a, b) =>
			a.code < b.code ? -1 : a.code > b.code ? 1 : 0,
		);
		for (const category of categories) {
			rows.push([
				...place,
				`crime.${category.name}`,
				"count",
				`${newest.year}-01-01`,
				`${newest.year}-12-31`,
				String(category.count),
				"",
				"",
				"",
				status,
				credit([crime.attribution]),
			]);
		}
	}
	return rows;
}

export function toCsv(rows: readonly Row[]): string {
	// Numbers stay numbers (a figure can be negative); every other cell is defused.
	const lines = rows.map((row) => row.map((cell) => (NUMBER.test(cell) ? cell : csvField(cell))).join(","));
	return `${[COLUMNS.join(","), ...lines].join("\r\n")}\r\n`;
}

async function main(): Promise<void> {
	const { positionals, values } = parseArgs({
		allowPositionals: true,
		options: { type: { type: "string" }, out: { type: "string" } },
	});
	const placeType = values.type;
	if (positionals.length === 0 || (placeType !== undefined && !isFigurePlaceType(placeType))) {
		console.error(
			"Usage: node src/place-figures.ts <place or type:slug>... [--type municipality|district|neighborhood] [--out figures.csv]",
		);
		process.exitCode = 2;
		return;
	}
	const client = clientFromEnv();
	const selected = new Map<string, PlaceSelector>();
	for (const name of positionals) {
		const place = await findPlace(client, name, placeType);
		selected.set(`${place.type}:${place.slug}`, place);
	}
	const rows: Row[] = [];
	for (const place of selected.values()) rows.push(...toRows(await getFigures(client, place)));

	const csv = toCsv(rows);
	if (values.out === undefined) process.stdout.write(csv);
	else await writeFile(values.out, csv);
	const places = selected.size === 1 ? "1 place" : `${selected.size} places`;
	console.error(`${rows.length} figures for ${places}; ${2 * selected.size} credits used`);
}

if (import.meta.main) {
	main().catch((error: unknown) => {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	});
}
