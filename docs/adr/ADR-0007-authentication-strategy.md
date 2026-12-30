# ADR-0007: Cookie sessions: short JWT plus rotating refresh tokens

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Browser SPA on the same origin as the API.

## Problem
How are sessions represented and protected?

## Decision
15-minute JWT access token and opaque refresh token, both HttpOnly cookies. Refresh tokens are stored hashed, rotated on use and grouped in a family; reuse revokes the family. Each request checks the family is still active, so logout is immediate. CSRF: signed double-submit token header plus Origin check. Argon2id password hashing. Database-backed rate limits.

## Alternatives considered
- Bearer tokens in localStorage: exposed to XSS.
- Managed identity (Auth0, Cognito, Clerk): good in production, external dependency and no offline mode.
- Opaque server sessions: equally valid; JWT was specified.

## Consequences
One indexed query per request for revocation. No SSO or MFA in v1.

## Risks
A weak `SECRET_KEY` breaks token integrity; startup rejects defaults in production.

## References
https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
