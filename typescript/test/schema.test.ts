import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";
import { Ajv2020 } from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { fixture } from "./helpers.ts";

const spec = JSON.parse(readFileSync(new URL("../../spec/huisly-data-api.json", import.meta.url), "utf8"));
const ajv = new Ajv2020({ strict: false, allErrors: true });
addFormats.default(ajv);
ajv.addSchema(spec, "spec");

function validator(schema: string) {
	const validate = ajv.getSchema(`spec#/components/schemas/${schema}`);
	assert.ok(validate, `the spec has no schema ${schema}`);
	return validate;
}

describe("fixtures match the OpenAPI spec", () => {
	const index = fixture<Record<string, string>>("index");
	for (const [name, schema] of Object.entries(index)) {
		it(`${name} is a valid ${schema}`, () => {
			const validate = validator(schema);
			assert.ok(validate(fixture(name)), ajv.errorsText(validate.errors));
		});
	}

	it("rejects a fixture that breaks the contract", () => {
		const property = fixture<Record<string, unknown>>("property");
		delete property["bagVerblijfsobjectId"];
		assert.equal(validator("Property")(property), false);
	});
});
