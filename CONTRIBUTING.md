# Contributing

Issues and pull requests are welcome, especially a bug in an example or a use case the examples
miss.

- Keep each example one readable file with no runtime dependencies.
- Change both languages together, so the TypeScript and Python versions do the same thing.
- A test for every behaviour you add; the tests must pass without an API key.
- Fixtures come from `fixtures/build.py`; edit that and run `python3 fixtures/build.py`, never the
  JSON files by hand.

Before you open a pull request:

```sh
(cd typescript && npm ci && npm run check)
(cd python && uv sync --locked && uv run ruff format --check . ../fixtures && uv run ruff check . ../fixtures && uv run mypy && uv run pytest)
```

Releases: add the version's section to [CHANGELOG.md](CHANGELOG.md), then push a tag such as
`v0.2.0` on that commit. The [release workflow](.github/workflows/release.yml) publishes the
GitHub release with that section as its notes.

By contributing you agree that your contribution is licensed under the [MIT license](LICENSE).
