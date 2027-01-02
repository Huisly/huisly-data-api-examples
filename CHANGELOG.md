# Changelog

Each version's section here becomes the notes of its GitHub release.

## Unreleased

- Added TypeScript and Python examples for the mortgage rates lenders ask now (CSV) and for a mortgage
  calculation by this year's lending norms. Updated the OpenAPI snapshot.

- Added optional `--offered-on` to both listing searches and updated the OpenAPI snapshot. Pricing and default searches are unchanged.

- Added TypeScript and Python examples for new-build projects, with a sample response including unit types.

- Added optional auction, rental duration and listing age filters and description versions to both listing examples. Updated the reference snapshot and fixtures.

## [0.1.0] - 2026-12-12

The first release. Every example runs in TypeScript (Node 24.2+) and Python (3.12+) on the standard
library, and is tested without an API key against fixtures built from the OpenAPI spec.

- **Listing search**: the open listings of one municipality, for rent or for sale, filtered on
  price and property type, newest first, saved as CSV and JSON.
- **Supply count**: open listings per wijk (CBS district) as CSV, to follow advertised supply
  week by week.
- **Address check**: BAG ids, the newest WOZ value and the registered energy label for a postal
  code and house number.
- **Neighbourhood figures**: population, housing, WOZ, energy labels, liveability and registered
  crime for a municipality, wijk or buurt, as CSV.
- **Sale estimate**: an indicative sale-price range for a home, with how the model did on recent
  sales. A model estimate, not an appraisal (taxatie).
- **Webhook receiver**: verifies signed listing events and stores them in a durable SQLite inbox
  before acknowledging.

A weekly job runs both test suites against the published spec.
