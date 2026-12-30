# Public demo security and deployment

This application is a mock-data internship demonstration, not a production payments or telephony service. Do not expose PostgreSQL, MongoDB, the local operations desk or the live trial port directly on the internet. The live Twilio callback listener is separate and verifies signatures and call/visit identity. It is the only port the voice tunnel is permitted to expose.

## Local reviewer setup

Follow the README to start PostgreSQL/MongoDB and `python -m backend.portal` (simulation port 8790). Customers see only bookings bound to their browser cookie; the admin desk requires a separately configured salted-password login. The simulator never requires a real number. The existing live test on 8793 is for consenting Twilio-verified trial recipients only; real calls have a persisted maximum of two attempts per recipient/hour and twelve attempts per 24 hours for the service, and are never enabled in public demo mode.

## HTTPS customer-only preview (optional, not deployed automatically)

Use a dedicated host with **disposable, separately configured mock PostgreSQL and MongoDB**, an HTTPS reverse proxy, and `STUDIO_PUBLIC_ORIGIN=https://your-reviewer-host.example`. Launch `python -m backend.portal` on that host; it binds loopback port 8790. Configure the proxy to preserve the exact public Host and Origin and forward ONLY the customer portal to that loopback port; enforce body limits, connection and IP rate limits at the proxy, and firewall the database ports. Do not inject a fake Origin or trust arbitrary X-Forwarded-For. The public mode hides admin login and rejects all admin endpoints, uses a distinct mock data schema, sets Secure browser cookies, and forcibly disables live calling. Model and tracing credentials are disabled by default for the public preview; an explicit `STUDIO_PUBLIC_MODEL=1` enables the model only if a responsible operator has separate quota protection. Set secrets on the server, never in files committed to Git. Only provide a separate authenticated operations demo to reviewers if its access has been approved. A cookie-bound visit is not an account login; production use requires verified identity and a recovery flow.

## Checklist

| Threat | Control |
|---|---|
| Script in username | Strict bounded string fields reject HTML tags/control characters; browser encodes displayed text; CSP disallows inline scripts and framing. |
| Change ID in URL | Server derives ownership from a random HttpOnly SameSite cookie, then queries only that owner's visits and history. Replies verify owned visit IDs. |
| /admin, role at signup | Admin shell is a login page in local mode, protected server-side APIs; public mode returns 404. No role/signup API. |
| Browser key exposure, .env in Git | Secrets exclusively server-side; secret variants and trace files ignored; static file allowlist. |
| Prompt injection | Only repair-specific structured extraction, bounded fields, exact FAQ quotes, no database/admin tools available to the model, deterministic checks and explicit change consent; obvious manipulation rejected. Not a universal injection defense. |
| Fake payment, modified price, redemption, negative items | No payment, coupon, reward or cart functionality; public request keys are allowlisted and unsupported fields and operations rejected. Inspection quote is server knowledge, not a client-submitted price. |
| Guess login | Salted PBKDF2 hash, bounded credential lengths, peer and global attempt limits. |
| Query database | Parameterized SQL and schema isolation, no database query route; do not expose database network ports. |
| Upload non-photo | No upload endpoints or file fields. Request content type and JSON size are restricted. |
| Abuse and replay | Rate and concurrency bounds, persisted owner/request unique index, repeated identical active booking returns the same ID, persisted trial call rate ledger. |
| CSRF, exposure | Exact Host/Origin, SameSite/HttpOnly cookie, HTTPS Secure cookie in public mode, no CORS wildcard, CSP and nosniff. |

Run `python -m unittest tests.security_checks -v` with disposable test databases. Existing assignment and workflow regression tests remain necessary. No code can guarantee absolute security: production readiness also needs TLS configuration verification, dependency vulnerability scanning, secret rotation if any historical leak is found, rate limiting at the edge, monitoring and real account/phone ownership verification before public telephone service.

For actual HTTP checks, launch the isolated fixture with STUDIO_BROWSER_TEST=1 and temporary fixture-only ADMIN_EMAIL/ADMIN_HASH; set SECURITY_TEST_EMAIL and SECURITY_TEST_PASSWORD to those temporary credentials and run python -m tests.security_http. Never run this script against private/live customer data. The callback forgery test uses a fake key and temporary local listener only.
