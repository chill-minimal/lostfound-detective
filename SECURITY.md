# Security policy

## Reporting a vulnerability
Please open a private [security advisory](https://github.com/srinivasa-reddy25/lostfound-detective/security/advisories/new) rather than a public issue. You will get a reply within 72 hours.

## What is protected, and how
| Asset | Protection |
|---|---|
| Finder's hidden detail, contact data | Never part of any response model (`ReportPublic`); tests assert they don't leak |
| Tracking codes | 192-bit random, stored only as SHA-256, compared in constant time, sent in a header (never a URL) |
| Ownership claims | 3 attempts, then the claim locks; pickup codes are single-use |
| Admin codes | Shown once at creation, stored only as a hash |
| Google sign-in | ID tokens verified server-side: signature, audience, issuer, expiry, verified email |
| Uploads | Magic-byte type check (JPEG/PNG/WebP), 5 MB cap, private Cloud Storage bucket, served through the API |
| Browser | Strict CSP (`'self'`, no inline scripts), HSTS, COOP/CORP, `X-Frame-Options: DENY`, `nosniff` |
| Abuse | Per-client POST rate limit keyed on the proxy-appended client address |
| Supply chain | Pinned dependencies, `pip-audit` in CI, weekly Dependabot updates, non-root container |
| AI | Untrusted text is passed to Gemini as delimited data; outputs are parsed into strict schemas and clamped |
| Cross-site writes (CSRF) | Browser POSTs whose `Origin` differs from `Host` are refused with 403 (`app/guards.py`) |
| Information disclosure | Unexpected errors return a generic message plus a request ID; details stay in server logs (`app/guards.py`) |
| Prompt injection | All user text sent to Gemini is wrapped by `untrusted()`: hidden and bidi characters removed, wrapper tags neutralised (`app/text.py`) |
| Mass assignment | JSON bodies reject unknown fields (`extra="forbid"`, `app/schemas.py`) |
