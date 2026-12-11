# Privacy, Trust & Accessibility Checklist

This checklist is a hardening backlog for SmartReceipt AI, which processes images of receipts that may contain personal or financial information. It is **not a compliance declaration**.

## Privacy and policy transparency
- [ ] Publish a privacy policy explaining receipt/image upload, OCR text and extracted fields, purpose, storage, retention, access, sharing, deletion and contact details.
- [ ] Publish terms of service and explain OCR/AI limitations, human-review expectations and acceptable use.
- [ ] Publish a cookie/storage policy and implement consent controls if non-essential cookies, analytics or tracking are introduced.
- [ ] Document retention and deletion for original images, processed images, OCR text, extracted data, logs, backups and temporary files.
- [ ] Provide a user-facing data deletion route if accounts or persistent user data are introduced.
- [ ] Collect only receipt data needed for the requested extraction; avoid unnecessary identifiers and redact sensitive information from logs.
- [ ] Review third-party OCR, AI, analytics, hosting and SDK services for what data they receive, retention, permissions, security and licensing.

## Security and honest claims
- [ ] Enforce upload size/dimension/type limits, validate actual file content, and keep uploaded files non-executable and isolated.
- [ ] Protect receipt images, OCR text and extracted financial details from unauthorized access; verify access controls before adding multi-user features.
- [ ] Never claim OCR is always accurate, tax-compliant, fraud-proof or guaranteed; show confidence/uncertainty and retain human review for questionable values.
- [ ] Do not publish fake reviews, testimonials, accuracy percentages or certifications.
- [ ] Disclose real costs, quotas, cloud processing and material limitations before use; no hidden fees.
- [ ] Use licensed stock images, icons, fonts and sample receipts; do not expose real people's receipt data in demo material.

## Accessibility
- [ ] Add meaningful alt text to informative images; decorative assets should be ignored by assistive technology.
- [ ] Ensure readable color contrast and avoid color-only status/error indicators.
- [ ] Make upload, review, correction and submit flows keyboard-accessible with visible focus and proper labels.
- [ ] Use clear error messages and accessible progress/status announcements for OCR processing.

## Children and legal review
- [ ] Decide whether children are an intended audience; if so, implement applicable age and parent/guardian consent safeguards.
- [ ] Review privacy, consumer and data-protection obligations for the actual deployment jurisdictions; do not claim legal compliance without validation.

## Release gate
- [ ] Test retention/deletion, access control, upload validation and accessibility.
- [ ] Review this checklist whenever data flows, external providers or deployment change.

**Status:** Planning checklist. Items are not verified as implemented.
