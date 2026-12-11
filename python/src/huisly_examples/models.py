"""The response fields these examples read, from spec/huisly-data-api.json (OpenAPI 3.1).

A subset: the API sends more, and may add fields and enum values at any time. The tests validate
every fixture against the full schemas in the spec.
"""

from __future__ import annotations

from typing import Literal, TypedDict

ListingType = Literal["for-sale", "for-rent"]


class PlaceReference(TypedDict):
    slug: str
    displayName: str


class FoundPlace(PlaceReference):
    type: str
    parent: PlaceReference | None


class Location(TypedDict):
    municipality: PlaceReference | None
    locality: PlaceReference | None
    district: PlaceReference | None
    neighborhood: PlaceReference | None
    publicSpace: PlaceReference | None


class Listing(TypedDict):
    id: str
    listingType: str
    propertySlug: str | None
    location: Location


class Pagination(TypedDict):
    nextCursor: str | None
    limit: int


class SearchListingsResponse(TypedDict):
    data: list[Listing]
    pagination: Pagination


class Attribution(TypedDict):
    provider: str
    publisher: str
    license: str


class RegisteredEnergyLabel(TypedDict):
    energyClass: str
    registeredOn: str
    validUntil: str
    attribution: Attribution


class WozValue(TypedDict):
    referenceDate: str  # the WOZ reference date (peildatum), YYYY-MM-DD
    value: int  # euros


class Property(TypedDict):
    slug: str
    bagVerblijfsobjectId: str | None
    bagNummeraanduidingId: str | None
    postalCode: str | None
    houseNumber: str | None
    houseLetter: str | None
    houseNumberAddition: str | None
    location: Location
    registeredEnergyLabel: RegisteredEnergyLabel | None
    wozValues: list[WozValue]
    dataHidden: bool


class AmbiguousAddressCandidate(TypedDict):
    houseLetter: str | None
    houseNumberAddition: str | None
    propertySlug: str
