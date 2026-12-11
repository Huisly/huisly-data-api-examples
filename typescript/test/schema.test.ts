import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { ajv, fixture, specSchema } from "./helpers.ts";

describe("fixtures match the OpenAPI spec", () => {
	const index = fixture<Record<string, string>>("index");
	for (const [name, schema] of Object.entries(index)) {
		it(`${name} is a valid ${schema}`, () => {
			const validate = specSchema(schema);
			assert.ok(validate(fixture(name)), ajv.errorsText(validate.errors));
		});
	}

	it("rejects a fixture that breaks the contract", () => {
		const property = fixture<Record<string, unknown>>("property");
		delete property["bagVerblijfsobjectId"];
		assert.equal(specSchema("Property")(property), false);
	});
});
