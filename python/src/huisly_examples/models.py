"""The response fields these examples read, from spec/huisly-data-api.json (OpenAPI 3.1).

A subset: the API sends more, and may add fields and enum values at any time. The tests validate
every fixture against the full schemas in the spec.
"""

from __future__ import annotations

from typing import Literal, TypedDict

ListingType = Literal["for-sale", "for-rent"]
PropertyType = Literal[
    "apartment", "house", "room", "studio", "land", "storage", "parking", "boat", "commercial"
]
PlaceInsightsPlaceType = Literal["municipality", "district", "neighborhood"]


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
    postalCode: PlaceReference | None
    publicSpace: PlaceReference | None


class ListingSource(TypedDict):
    url: str


class Listing(TypedDict):
    id: str
    listingType: str
    propertyType: str
    priceCents: str | None  # euro cents as a string; the monthly rent for a rental
    livingAreaM2: int | None
    bedrooms: int | None
    rooms: int | None
    energyLabel: str | None
    state: str
    listedAt: str
    houseNumber: str | None
    houseLetter: str | None
    houseNumberAddition: str | None
    propertySlug: str | None
    location: Location
    sources: list[ListingSource]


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


class Period(TypedDict):
    type: str  # date, month, quarter or year
    start: str
    end: str


class MetricValue(TypedDict):
    period: Period
    value: float


class MetricComparison(TypedDict):
    place: str  # district, municipality or country
    value: float


class PlaceMetric(TypedDict):
    key: str
    unit: str
    latest: MetricValue
    comparisons: list[MetricComparison]


class Liveability(TypedDict):
    measurementYear: int
    score: float


class CrimeCategory(TypedDict):
    code: str
    name: str
    count: int


class CrimeYear(TypedDict):
    year: int
    status: str
    categories: list[CrimeCategory]


class PlaceAttribution(TypedDict):
    publisher: str
    license: str
    licenseUrl: str


class Crime(TypedDict):
    years: list[CrimeYear]
    attribution: PlaceAttribution


class PlaceInsights(TypedDict):
    type: PlaceInsightsPlaceType
    slug: str
    displayName: str
    cbsCode: str
    municipality: PlaceReference | None
    district: PlaceReference | None
    metrics: list[PlaceMetric]
    liveability: Liveability | None
    crime: Crime | None
    attribution: list[PlaceAttribution]


class ValuationScenario(TypedDict):
    basis: str  # registered_area, advertised_area or completed_unit
    areaM2: float
    lowCents: str
    highCents: str
    pointCents: str
    likelyLowCents: str | None
    likelyHighCents: str | None


class ValuationEvidence(TypedDict):
    through: str
    testedSales: int
    coverage: float
    targetCoverage: float
    likelyCoverage: float | None


class ValuationComparables(TypedDict):
    radiusM: int
    total: int


class ValuationSource(TypedDict):
    label: str
    license: str
    url: str


class SaleValuation(TypedDict):
    status: str
    asOf: str
    method: str
    askingPriceCents: str | None
    badge: str | None
    groundLease: str
    scenarios: list[ValuationScenario]
    evidence: ValuationEvidence
    property: Property | None
    comparables: ValuationComparables
    sources: list[ValuationSource]


class MortgagePeriod(TypedDict):
    kind: str
    fromYears: int | None
    toYears: int | None


class MortgageLoanClass(TypedDict):
    nhg: bool
    abovePercent: float | None
    upToPercent: float | None


class MortgageRate(TypedDict):
    period: MortgagePeriod
    loanClass: MortgageLoanClass
    nominalRatePercent: float


class MortgageRateList(TypedDict):
    productName: str
    repayments: list[str]
    energyLabels: str | None  # None: the rates before a discount for the energy label
    listDate: str | None
    lastReadAt: str
    countsUntil: str
    rates: list[MortgageRate]


class MortgageLender(TypedDict):
    name: str
    sourceUrl: str | None  # None when the lender allows no link without permission
    lists: list[MortgageRateList]


class MortgageRates(TypedDict):
    lendersShown: int
    lendersKnown: int
    lenders: list[MortgageLender]


class MortgageNotice(TypedDict):
    nl: str
    en: str


class MortgageCalculation(TypedDict):
    status: str
    rulesYear: int
    priceCents: str
    loanCents: str
    maximumLoanCents: str | None
    monthlyPaymentCents: str
    ownMoneyNeededCents: str
    ownMoneyShortCents: str
    notice: MortgageNotice
