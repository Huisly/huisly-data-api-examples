/**
 * The response fields these examples read, from spec/huisly-data-api.json (OpenAPI 3.1). They are a
 * subset: the API sends more, and may add fields and enum values at any time. The tests validate
 * every fixture against the full schemas in the spec.
 */

export type PlaceType =
	| "municipality"
	| "locality"
	| "district"
	| "neighborhood"
	| "postal-code"
	| "public-space";

export type ListingType = "for-sale" | "for-rent";

export const PROPERTY_TYPES = [
	"apartment",
	"house",
	"room",
	"studio",
	"land",
	"storage",
	"parking",
	"boat",
	"commercial",
] as const;
export type PropertyType = (typeof PROPERTY_TYPES)[number];

/** The kinds of place with figures: municipality, district (wijk) or neighbourhood (buurt). */
export type FigurePlaceType = "municipality" | "district" | "neighborhood";

export interface PlaceReference {
	slug: string;
	displayName: string;
}

export interface FoundPlace extends PlaceReference {
	type: PlaceType;
	parent: (PlaceReference & { type: PlaceType }) | null;
}

export interface SearchPlacesResponse {
	data: FoundPlace[];
}

export interface Location {
	municipality: PlaceReference | null;
	district: PlaceReference | null;
	neighborhood: PlaceReference | null;
}

export interface ListingLocation extends Location {
	locality: PlaceReference | null;
	postalCode: PlaceReference | null;
	publicSpace: PlaceReference | null;
}

export interface Listing {
	id: string;
	listingType: ListingType;
	propertyType: string;
	/** Euro cents as a string; the monthly rent for a rental. */
	priceCents: string | null;
	livingAreaM2: number | null;
	bedrooms: number | null;
	rooms: number | null;
	energyLabel: string | null;
	state: string;
	listedAt: string;
	houseNumber: string | null;
	houseLetter: string | null;
	houseNumberAddition: string | null;
	propertySlug: string | null;
	location: ListingLocation;
	sources: { url: string }[];
}

export interface SearchListingsResponse {
	data: Listing[];
	pagination: { nextCursor: string | null; limit: number };
}

export interface Attribution {
	provider: string;
	publisher: string;
	license: string;
	licenseUrl: string | null;
}

export interface RegisteredEnergyLabel {
	energyClass: string;
	registeredOn: string;
	validUntil: string;
	attribution: Attribution;
}

export interface WozValue {
	/** The WOZ reference date (peildatum), `YYYY-MM-DD`. */
	referenceDate: string;
	/** Euros, as a number. */
	value: number;
}

export interface Property {
	slug: string;
	bagVerblijfsobjectId: string | null;
	bagNummeraanduidingId: string | null;
	bagPandIds: string[];
	postalCode: string | null;
	houseNumber: string | null;
	houseLetter: string | null;
	houseNumberAddition: string | null;
	location: Location & { publicSpace: PlaceReference | null; locality: PlaceReference | null };
	registeredEnergyLabel: RegisteredEnergyLabel | null;
	wozValues: WozValue[];
	dataHidden: boolean;
}

export interface AmbiguousAddressCandidate {
	houseLetter: string | null;
	houseNumberAddition: string | null;
	propertySlug: string;
}

export interface Period {
	/** date, month, quarter or year */
	type: string;
	start: string;
	end: string;
}

export interface PlaceMetric {
	key: string;
	unit: string;
	latest: { period: Period; value: number };
	/** The same figure for the district, municipality and country (`place`). */
	comparisons: { place: string; value: number }[];
}

export interface PlaceAttribution {
	publisher: string;
	license: string;
	licenseUrl: string;
}

export interface PlaceInsights {
	type: FigurePlaceType;
	slug: string;
	displayName: string;
	cbsCode: string;
	municipality: PlaceReference | null;
	district: PlaceReference | null;
	metrics: PlaceMetric[];
	liveability: { measurementYear: number; score: number } | null;
	crime: {
		years: {
			year: number;
			status: string;
			categories: { code: string; name: string; count: number }[];
		}[];
		attribution: PlaceAttribution;
	} | null;
	attribution: PlaceAttribution[];
}

export interface ValuationScenario {
	/** registered_area (BAG), advertised_area or completed_unit */
	basis: string;
	areaM2: number;
	lowCents: string;
	highCents: string;
	pointCents: string;
	likelyLowCents: string | null;
	likelyHighCents: string | null;
}

export interface SaleValuation {
	status: string;
	asOf: string;
	method: string;
	askingPriceCents: string | null;
	badge: string | null;
	groundLease: string;
	scenarios: ValuationScenario[];
	evidence: {
		through: string;
		testedSales: number;
		coverage: number;
		targetCoverage: number;
		likelyCoverage: number | null;
	};
	property: Property | null;
	comparables: { radiusM: number; total: number };
	sources: { label: string; license: string; url: string }[];
}

export interface MortgageRates {
	lendersShown: number;
	lendersKnown: number;
	lenders: {
		name: string;
		/** Null when the lender allows no link without permission. */
		sourceUrl: string | null;
		lists: {
			productName: string;
			repayments: string[];
			/** Null: the rates before a discount for the energy label. */
			energyLabels: string | null;
			listDate: string | null;
			lastReadAt: string;
			countsUntil: string;
			rates: {
				period: { kind: string; fromYears: number | null; toYears: number | null };
				loanClass: { nhg: boolean; abovePercent: number | null; upToPercent: number | null };
				nominalRatePercent: number;
			}[];
		}[];
	}[];
}

export interface MortgageCalculation {
	status: string;
	rulesYear: number;
	priceCents: string;
	loanCents: string;
	maximumLoanCents: string | null;
	monthlyPaymentCents: string;
	ownMoneyNeededCents: string;
	ownMoneyShortCents: string;
	notice: { nl: string; en: string };
}
