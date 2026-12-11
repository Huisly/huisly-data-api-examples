# Security

Report a vulnerability in these examples or in the Huisly Data API to security@huisly.nl
([security.txt](https://www.huisly.nl/.well-known/security.txt)), or privately through
[GitHub's advisory form](https://github.com/Huisly/huisly-data-api-examples/security/advisories/new).
Please do not open a public issue for it.

Revoke an exposed API key immediately in the [console](https://www.huisly.nl/business).
If a webhook signing secret is exposed, delete that endpoint and register it again for a new
secret. Routine rotation keeps the old secret in use for 24 hours. Treat exposed credentials as
compromised even after removing them from Git history because clones and caches can retain them.
