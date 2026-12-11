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

export interface Listing {
	id: string;
	listingType: ListingType;
	propertySlug: string | null;
	location: Location;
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
