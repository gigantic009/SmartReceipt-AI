# SmartReceipt AI Modern Document Intelligence Upgrade Plan

## Goal

Evolve SmartReceipt AI into a reliable, privacy-conscious financial-document intelligence workspace. Preserve the existing FastAPI + OCR + SQLite + browser-app architecture and its deterministic extraction path. Keep optional local AI strictly optional and evidence-gated.

## Baseline

This plan starts from `upgrade/smartreceipt-fullstack-readiness`, which already contains account registration/login, opaque revocable sessions, owner-scoped receipt access, OCR extraction, review/correction workflows, audit events, history search, reconciliation suggestions, and a browser interface. Do not regress these controls.

A separate experimental branch, `feature/global-billing-platform`, contains broader document formats, PDF support, line-item candidates, budgets, bank CSV workflows, analytics, reports, and a grounded finance assistant. These features are candidates for selective integration only after security and test review; do not merge that branch wholesale because its README explicitly identifies missing authentication and multi-user isolation.

## Product and engineering references

Use these as design/engineering references, not as code to copy:

- [Receipt Extractor](https://github.com/srishtykapur/receipt-extractor): embedded PDF text with OCR fallback, preprocessing, structured extraction, and reviewable history.
- [OCR Expense Intelligence](https://github.com/vgandhi1/OCR-Expense-Intelligence): async OCR, confidence metadata, vendor normalization, analytics, and operational endpoints.
- [Texas HHS document OCR/AI reference architecture](https://www.hhs.texas.gov/sites/default/files/documents/ai-guidelines-and-reference-architecture.pdf): separation of ingestion, extraction, enrichment, and analytics.
- [OWASP ASVS](https://owasp.org/www-project-application-security-verification-standard/): application security verification.
- [OWASP Observability and Telemetry Security](https://cheatsheetseries.owasp.org/cheatsheets/Observability_and_Telemetry_Pipeline_Security_Cheat_Sheet.html): telemetry minimization and redaction.

## Upgrade workstreams

### P0 — Secure, dependable document lifecycle

- Add end-to-end tests for register/login/logout, session revocation, cross-account receipt access denial, image download authorization, review edits, exports, and deletion.
- Add upload quotas and per-account/IP rate limits; reject oversized, malformed, polyglot, unsupported, and decompression-bomb files safely.
- Ensure every receipt, image, export, correction event, and reconciliation query is owner-scoped.
- Add retention controls and verify deletion behavior across database rows, original images, processed images, temporary files, and documented backup retention.
- Add safe structured logs with request IDs; never log OCR text, receipt images, names, addresses, payment identifiers, session tokens, or raw financial fields.
- Add operational health/readiness checks that distinguish API availability from OCR/database readiness.

### P1 — Modern document ingestion and review

- Support PDF text extraction first, then OCR fallback for scanned pages; preserve page-level provenance.
- Add bounded multi-page and batch processing with explicit job states, cancellation, and retry-safe processing identifiers.
- Store per-field evidence: source page, OCR snippet/coordinates where available, parser rule/model source, and confidence signal.
- Present extracted values beside the source image/PDF with clear uncertainty indicators and fast correction controls.
- Detect exact duplicates by content hash and explain the match; do not claim visual duplicate detection unless implemented and evaluated.
- Add line-item candidates conservatively; never fabricate missing totals or silently reconcile discrepancies.
- Add multi-language OCR only when language packs are installed and tested against a representative dataset.

### P2 — Financial intelligence and workflow

- Add currency-aware expense analytics; never aggregate unlike currencies without an explicit exchange-rate source and timestamp.
- Add vendor normalization, editable categories, budgets, and receipt-to-bank-transaction match suggestions.
- Require explicit human confirmation for every match, correction, approval, or reconciliation decision.
- Add CSV/XLSX/PDF exports with spreadsheet formula-injection protection and private/no-store response headers.
- Keep any assistant bounded to authorized saved records and deterministic calculations; show supporting records and date ranges for each answer.

### P3 — Measured quality and operations

- Create a versioned, synthetic/consented evaluation dataset with ground-truth merchant, date, currency, subtotal, tax, total, and line-item labels.
- Report field-level precision/recall, exact-match rates, numeric tolerance, review rate, and failure cases by document type and language.
- Treat Tesseract confidence as a recognition signal, not a calibrated probability that a parsed financial field is correct.
- Add OpenTelemetry-compatible traces and metrics with strict sensitive-data allowlists/redaction.
- Add database migrations, backup/restore drills, deployment rollback instructions, and dependency/security scanning.
- Consider object storage or PostgreSQL only when measured workload and deployment requirements justify the added complexity.

## Acceptance criteria

- No unauthenticated access to any user's receipt metadata, OCR text, image, export, or review history.
- Every extraction result is traceable to source evidence and can be corrected by the owner.
- Low-confidence or inconsistent results require review; no missing financial values are invented.
- PDF, image, malformed-file, large-file, duplicate, and multi-page cases are covered by tests.
- Evaluation metrics are reproducible and based on a documented dataset; no unsupported accuracy claims.
- The local deterministic pipeline works without paid APIs or hosted AI.
- All optional AI enrichment is disabled by default, local-only unless explicitly redesigned, and cannot bypass review.

## Non-goals

No automatic accounting/tax filing, automatic bank reconciliation, silent approval, general-purpose financial chatbot, mandatory paid AI provider, or claims of tax/legal certification.
