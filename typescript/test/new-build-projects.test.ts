import assert from "node:assert/strict";
import { it } from "node:test";
import { createClient } from "../src/client.ts";
import { projects } from "../src/new-build-projects.ts";
import { fixture, mockApi } from "./helpers.ts";

it("requests one project page and continues only with a supplied cursor", async () => {
	const body = fixture("new-build-projects");
	await using api = await mockApi([{ body }, { body }]);
	const client = createClient({ apiKey: "k", baseUrl: api.baseUrl });
	const page = await projects(client);
	assert.deepEqual(page, body);
	assert.equal(page.data[0]?.unitTypes[0]?.name, "Garden house");
	assert.equal(api.requests.length, 1);
	await projects(client, "next");
	const query = {
		placeType: "municipality",
		placeSlug: "amsterdam-gsxxzjaz98rj",
		listingType: "for-sale",
		limit: "20",
	};
	for (const [i, req] of api.requests.entries()) {
		assert.equal(req.method, "GET");
		assert.equal(req.url.pathname, "/data/v1/new-build-projects");
		assert.deepEqual(
			Object.fromEntries(req.url.searchParams),
			i === 0 ? query : { ...query, cursor: "next" },
		);
	}
});
