/**
 * Check a Dutch address for an intake form: postal code and house number in, the BAG ids, the
 * newest WOZ value and the registered energy label out.
 *
 *   node src/address-check.ts 1015CC 999 --addition 2
 *
 * One property lookup costs 2 credits. An unknown or ambiguous address is free (400 and 409 are
 * not charged), and the 409 lists the letters and additions to choose from.
 * Reference: https://docs.huisly.nl/#tag/properties/GET/data/v1/properties/lookup
 */
import { parseArgs } from "node:util";
import { clientFromEnv, HuislyApiError, type HuislyClient } from "./client.ts";
import type { AmbiguousAddressCandidate, Property } from "./types.ts";

export interface AddressQuery {
	postalCode: string;
	houseNumber: string;
	houseLetter?: string;
	houseNumberAddition?: string;
}

export interface AddressCheck {
	propertySlug: string;
	address: string;
	bagVerblijfsobjectId: string | null;
	bagNummeraanduidingId: string | null;
	woz: { value: number; referenceDate: string } | null;
	energyLabel: {
		energyClass: string;
		registeredOn: string;
		validUntil: string;
		/** Show this with the label: EP-Online's terms ask for it. */
		source: string;
	} | null;
}

export type AddressCheckResult =
	| { status: "found"; check: AddressCheck }
	| { status: "ambiguous"; candidates: AmbiguousAddressCandidate[] }
	| { status: "unknown_address" };

const POSTAL_CODE = /^[1-9][0-9]{3}[A-Z]{2}$/;
const HOUSE_NUMBER = /^[1-9][0-9]{0,4}$/;

/** "1015 cc" -> "1015CC". Throws on anything that cannot be a Dutch postal code. */
export function normalizePostalCode(input: string): string {
	const postalCode = input.replace(/\s+/g, "").toUpperCase();
	if (!POSTAL_CODE.test(postalCode)) {
		throw new RangeError(`Not a Dutch postal code: "${input}" (expected e.g. 1015 CC)`);
	}
	return postalCode;
}

export async function checkAddress(client: HuislyClient, query: AddressQuery): Promise<AddressCheckResult> {
	const houseNumber = query.houseNumber.trim();
	if (!HOUSE_NUMBER.test(houseNumber)) {
		throw new RangeError(`Not a house number: "${query.houseNumber}"`);
	}
	try {
		const property = await client.get<Property>("/data/v1/properties/lookup", {
			postalCode: normalizePostalCode(query.postalCode),
			houseNumber,
			houseLetter: query.houseLetter?.trim() || undefined,
			houseNumberAddition: query.houseNumberAddition?.trim() || undefined,
		});
		return { status: "found", check: summarize(property) };
	} catch (error) {
		if (error instanceof HuislyApiError) {
			if (error.code === "ambiguous_address") {
				const { candidates } = error.details as { candidates: AmbiguousAddressCandidate[] };
				return { status: "ambiguous", candidates };
			}
			if (error.code === "unknown_address") {
				return { status: "unknown_address" };
			}
		}
		throw error;
	}
}

export function summarize(property: Property): AddressCheck {
	const newestWoz = property.wozValues.reduce<Property["wozValues"][number] | null>(
		(newest, woz) => (newest === null || woz.referenceDate > newest.referenceDate ? woz : newest),
		null,
	);
	const label = property.registeredEnergyLabel;
	return {
		propertySlug: property.slug,
		address: formatAddress(property),
		bagVerblijfsobjectId: property.bagVerblijfsobjectId,
		bagNummeraanduidingId: property.bagNummeraanduidingId,
		woz: newestWoz && { value: newestWoz.value, referenceDate: newestWoz.referenceDate },
		energyLabel: label && {
			energyClass: label.energyClass.toUpperCase(),
			registeredOn: label.registeredOn,
			validUntil: label.validUntil,
			source: label.attribution.publisher,
		},
	};
}

/** "Keizersgracht 999-2, 1015CC Amsterdam", from the parts the API returns. */
export function formatAddress(property: Property): string {
	const street = property.location.publicSpace?.displayName ?? "";
	const number = [
		property.houseNumber ?? "",
		property.houseLetter ?? "",
		property.houseNumberAddition ? `-${property.houseNumberAddition}` : "",
	].join("");
	const town = property.location.locality?.displayName ?? "";
	return `${street} ${number}, ${property.postalCode ?? ""} ${town}`.replace(/\s+/g, " ").trim();
}

async function main(): Promise<void> {
	const { positionals, values } = parseArgs({
		allowPositionals: true,
		options: { letter: { type: "string" }, addition: { type: "string" } },
	});
	const [postalCode, houseNumber] = positionals;
	if (postalCode === undefined || houseNumber === undefined) {
		console.error(
			"Usage: node src/address-check.ts <postal code> <house number> [--letter A] [--addition 2]",
		);
		process.exitCode = 2;
		return;
	}
	const result = await checkAddress(clientFromEnv(), {
		postalCode,
		houseNumber,
		...(values.letter === undefined ? {} : { houseLetter: values.letter }),
		...(values.addition === undefined ? {} : { houseNumberAddition: values.addition }),
	});
	console.log(JSON.stringify(result, null, 2));
	if (result.status !== "found") process.exitCode = 1;
}

if (import.meta.main) {
	main().catch((error: unknown) => {
		console.error(error instanceof Error ? error.message : error);
		process.exitCode = 1;
	});
}
