# Authentication and authorization

## Sessions (ADR-0007)
```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  B->>A: POST /auth/login (email, password)
  A->>A: Argon2id verify (dummy hash if no such user)
  A-->>B: Set-Cookie sp_access (JWT 15 min, HttpOnly), sp_refresh (opaque, HttpOnly, path /api/v1/auth), sp_csrf (readable)
  B->>A: write request + X-CSRF-Token
  A->>A: verify JWT, CSRF HMAC for this session, session family not revoked
  B->>A: POST /auth/refresh (after 401)
  A->>A: rotate: mark old token used, issue new in same family
```
- **Access token:** HS256 JWT with `sub`, `sid` (session family), `exp`, `typ=access`. `SECRET_KEY` must be ≥32 random characters; the application refuses to start in production with the default or `COOKIE_SECURE=false`.
- **Refresh token:** 256-bit random, stored as SHA-256. Rotated on every use. **Reuse of a rotated token revokes the whole family** and is audited.
- **Immediate revocation:** each request checks the family still has an unrevoked token (one indexed query). Logout, password reset, user deactivation and token reuse therefore end sessions at once, not at JWT expiry.
- **CSRF:** `X-CSRF-Token` must equal an HMAC of the session family ID (compared in constant time), plus an `Origin` allow-list check on all unsafe methods. Cookies are `SameSite=Lax`. There is no CORS middleware: the SPA is same-origin behind nginx (or the Vite proxy).
- **Passwords:** Argon2id; ≥10 characters, upper+lower+digit, no part of the email local-part, ≤128. Login errors and timing do not reveal whether an account exists.
- **Reset:** single-use 256-bit token, 30-minute expiry, hashed at rest, sent in the URL **fragment** (never in server logs), invalidates other reset tokens and all sessions. The request endpoint always answers 202.
- **Rate limits** (PostgreSQL fixed window, shared by all workers): register 5/min/IP, login 30/min/IP and 8/min per IP+email, refresh 60/min, reset request 3/min, reset confirm 10/min, chat messages 30/min/user.
- **Provisioning:** public registration only creates CUSTOMER accounts (the role is not an accepted field). Staff are created by an administrator (`POST /users/staff`) or by `python -m app.cli create-admin`.

## Authorization
| Role | Can |
|---|---|
| CUSTOMER | own conversations, orders, tickets (create, close), profile |
| SUPPORT_AGENT | tenant tickets (assign, status, notes), customers, handed-off conversations (reply, return to assistant, close), read knowledge |
| ADMIN | everything above, plus approvals, document upload/delete/re-index, analytics, agent events, audit log, settings, staff management |

Checks happen in FastAPI dependencies (`Staff`, `Admin`) and in every query (tenant and owner filters). The frontend hides what a role cannot use but is not relied upon. Customer-supplied `customer_id` is ignored when creating tickets. Staff cannot disable their own account.
