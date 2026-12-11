# Security Policy

## Supported Versions

Security fixes are prioritized for the latest version on the default branch. Older snapshots may not receive fixes.

## Reporting a Vulnerability

Please do not publish exploitable details in a public issue.

Report suspected vulnerabilities privately through GitHub's **Report a vulnerability** feature (Security tab / private vulnerability reporting), when enabled. Include a clear description, affected files or versions, reproduction steps, impact, and suggested mitigation if known.

Please allow time to investigate and fix the issue before public disclosure.

## Security Practices

- Never commit passwords, tokens, API keys, private keys, or production data.
- Keep dependencies and GitHub Actions updated.
- Validate untrusted input and enforce authorization server-side.
- Use least privilege for credentials, services, and deployment.
- Review automated security findings and test fixes before release.
