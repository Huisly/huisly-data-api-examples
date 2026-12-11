"""Every fixture is a valid response or webhook body under the OpenAPI spec."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from tests.conftest import FIXTURES, fixture

SPEC_URI = "urn:huisly:spec"
SPEC = json.loads(
    (Path(__file__).resolve().parents[2] / "spec" / "huisly-data-api.json").read_text()
)
REGISTRY: Registry[Any] = Registry().with_resource(
    SPEC_URI, Resource.from_contents(SPEC, default_specification=DRAFT202012)
)
INDEX: dict[str, str] = json.loads((FIXTURES / "index.json").read_text())


def validator(schema: str) -> Draft202012Validator:
    return Draft202012Validator(
        {"$ref": f"{SPEC_URI}#/components/schemas/{schema}"},
        registry=REGISTRY,
        format_checker=FormatChecker(),
    )


@pytest.mark.parametrize(("name", "schema"), sorted(INDEX.items()))
def test_fixture_matches_the_spec(name: str, schema: str) -> None:
    errors = [error.message for error in validator(schema).iter_errors(fixture(name))]
    assert errors == []


def test_a_fixture_that_breaks_the_contract_fails() -> None:
    broken = fixture("property")
    del broken["bagVerblijfsobjectId"]
    assert not validator("Property").is_valid(broken)
