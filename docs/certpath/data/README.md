# CertPath data pipeline

`certifications.json` is the canonical CertPath dataset. Browser data and
individual detail pages are generated from it; do not maintain separate copies
of certification records in page scripts.

## Current provenance

- `electric_certificates.csv` is imported as legacy repository data.
- Legacy academic-credit values are retained only under
  `academicCreditRecognition.legacyValues`.
- Every legacy credit value has `verificationStatus: "legacy_unverified"`.
- Missing official information remains `null`.
- A blank field must never be filled by inference or marketing copy.

## Build workflow

From the repository root:

```bash
python3 scripts/import_legacy_certifications.py
python3 scripts/build_certpath.py
```

The importer is deterministic and preserves IDs, Korean names, subcategories,
job classification numbers, discontinued labels, and legacy URLs. The builder
validates the core contract, writes `assets/data.js`, and creates static detail
pages under `certifications/`.

## Future source adapters

Future importers can be added beside the legacy importer for:

- Korean Public Data Portal datasets
- Q-Net qualification and examination publications
- National Institute for Lifelong Education credit-recognition standards
- Official CSV and PDF publications

Each adapter should:

1. store the official source URL and publication date;
2. update only fields present in that source;
3. set field-level verification status to `verified_official`;
4. record `lastVerifiedDate`;
5. retain legacy values and provenance for auditability;
6. fail when record matching is ambiguous.

API endpoints, identifiers, and credentials must come from real provider
documentation. API keys belong in GitHub Actions secrets or another server-side
secret store and must never be written to `assets/data.js`, HTML, repository
files, or other client-visible output.

## Scheduled updates

A future GitHub Actions workflow can run source adapters, validate the JSON
against `certifications.schema.json`, rebuild static output, and open a review
pull request. No scheduled workflow or unverified API integration is enabled
yet.
