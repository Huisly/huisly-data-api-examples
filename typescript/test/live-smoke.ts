/**
 * A smoke test against the real API, for whoever holds a key. Not part of `npm test`.
 *
 *   HUISLY_API_KEY=huis_live_... npm run smoke            # free calls only
 *   HUISLY_API_KEY=huis_live_... npm run smoke -- --paid  # plus 3 credits: one lookup, one page
 */
import assert from "node:assert/strict";
import { checkAddress } from "../src/address-check.ts";
import { clientFromEnv } from "../src/client.ts";
import { findMunicipality } from "../src/supply-count.ts";
import type { SearchListingsResponse } from "../src/types.ts";

const client = clientFromEnv();
const paid = process.argv.includes("--paid");

const balance = await client.get<{ balance: string }>("/data/v1/balance");
console.log(`balance: ${balance.balance} credits`);

const utrecht = await findMunicipality(client, "Utrecht");
console.log(`place search: Utrecht is ${utrecht.slug}`);

interface FoundAddress {
	type: string;
	postalCode: string | null;
	houseNumber: string;
	houseLetter: string | null;
	houseNumberAddition: string | null;
}
const addresses = await client.get<{ data: FoundAddress[] }>("/data/v1/addresses/search", {
	q: "Domplein 29 Utrecht",
	limit: "1",
});
const home = addresses.data.find((result) => result.type === "address");
assert.ok(home?.postalCode, "the address search found no home");
console.log(`address search: ${home.postalCode} ${home.houseNumber}`);

if (paid) {
	const result = await checkAddress(client, {
		postalCode: home.postalCode,
		houseNumber: home.houseNumber,
		...(home.houseLetter ? { houseLetter: home.houseLetter } : {}),
		...(home.houseNumberAddition ? { houseNumberAddition: home.houseNumberAddition } : {}),
	});
	console.log(`property lookup (2 credits): ${result.status}`);
	const page = await client.post<SearchListingsResponse>("/data/v1/listings/search", {
		listingType: "for-rent",
		places: [{ type: "municipality", slug: utrecht.slug }],
		limit: 1,
	});
	console.log(
		`listing search (1 credit): ${page.data.length} listing, next page: ${page.pagination.nextCursor !== null}`,
	);
}
console.log("smoke test passed");
