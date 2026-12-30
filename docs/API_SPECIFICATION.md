# API specification

Base path `/api/v1`. Interactive OpenAPI: `/api/docs` (disabled when `ENVIRONMENT=production`); schema at `/api/openapi.json`. The table below is generated from the application's own OpenAPI document.

## Conventions
- **Auth:** HttpOnly cookies set by login/register/refresh. State-changing requests need `X-CSRF-Token` (returned in the session response and in the readable `sp_csrf` cookie).
- **Pagination:** `?page=1&page_size=20` (max 100) → `{items, total, page, page_size}`. `sort=<field>` or `-<field>` from a per-endpoint whitelist; `q` free-text search.
- **Errors:** `{"error": {"code", "message", "details", "request_id"}}`. Codes: `validation_error` (422), `unauthorized` (401), `forbidden` (403), `not_found` (404; also returned for other tenants' or other customers' records), `conflict` (409), `payload_too_large` (413), `rate_limited` (429), `internal_error` (500). `X-Request-ID` is echoed on every response.
- **Idempotency:** `POST /tickets` honours an `Idempotency-Key` header; `POST …/messages` honours `client_message_id` in the body.
- **Streaming:** `POST /conversations/{id}/messages` with `Accept: text/event-stream` returns events `accepted`, `status`, `token`, `message`, `error`, `done`. Without it, a JSON `{user_message, reply}`.

## Endpoints

| Method | Path | Who | Summary |
|---|---|---|---|
| GET | `/api/v1/agent-events` | admin | Agent Events |
| GET | `/api/v1/analytics/agent` | admin | Agent Analytics |
| GET | `/api/v1/analytics/overview` | admin | Overview |
| GET | `/api/v1/analytics/tickets` | admin | Ticket Analytics |
| GET | `/api/v1/approvals` | admin | List Approvals |
| GET | `/api/v1/approvals/{approval_id}` | admin | Get Approval |
| POST | `/api/v1/approvals/{approval_id}/approve` | admin | Approve |
| POST | `/api/v1/approvals/{approval_id}/reject` | admin | Reject |
| GET | `/api/v1/audit-logs` | admin | Audit Logs |
| POST | `/api/v1/auth/login` | public | Login |
| POST | `/api/v1/auth/logout` | cookie | Logout |
| GET | `/api/v1/auth/me` | any signed-in | Me |
| PATCH | `/api/v1/auth/me` | any signed-in | Update Me |
| POST | `/api/v1/auth/password-reset/confirm` | public | Reset Confirm |
| POST | `/api/v1/auth/password-reset/request` | public | Reset Request |
| POST | `/api/v1/auth/refresh` | cookie | Refresh |
| POST | `/api/v1/auth/register` | public | Register |
| POST | `/api/v1/conversations` | customer creates; list: any (scoped) | Create |
| GET | `/api/v1/conversations` | customer creates; list: any (scoped) | List Conversations |
| GET | `/api/v1/conversations/{conversation_id}` | customer creates; list: any (scoped) | Get |
| PATCH | `/api/v1/conversations/{conversation_id}` | customer creates; list: any (scoped) | Set Status |
| POST | `/api/v1/conversations/{conversation_id}/handoff` | customer creates; list: any (scoped) | Handoff |
| GET | `/api/v1/conversations/{conversation_id}/messages` | customer creates; list: any (scoped) | Messages |
| POST | `/api/v1/conversations/{conversation_id}/messages` | customer creates; list: any (scoped) | Send |
| GET | `/api/v1/customers` | staff | List Customers |
| GET | `/api/v1/customers/{customer_id}` | staff | Get Customer |
| POST | `/api/v1/knowledge/documents` | POST admin; GET staff | Upload |
| GET | `/api/v1/knowledge/documents` | POST admin; GET staff | List Documents |
| GET | `/api/v1/knowledge/documents/{document_id}` | POST admin; GET staff | Get Document |
| DELETE | `/api/v1/knowledge/documents/{document_id}` | POST admin; GET staff | Delete Document |
| POST | `/api/v1/knowledge/documents/{document_id}/reindex` | POST admin; GET staff | Reindex |
| POST | `/api/v1/knowledge/search` | staff | Search |
| GET | `/api/v1/orders` | any (scoped) | List Orders |
| GET | `/api/v1/orders/{order_id}` | any (scoped) | Get Order |
| GET | `/api/v1/settings` | admin | Read Settings |
| PATCH | `/api/v1/settings` | admin | Update Settings |
| GET | `/api/v1/system/status` | admin | System Status |
| POST | `/api/v1/tickets` | any (scoped) | Create Ticket |
| GET | `/api/v1/tickets` | any (scoped) | List Tickets |
| GET | `/api/v1/tickets/{ticket_id}` | any (scoped) | Get Ticket |
| PATCH | `/api/v1/tickets/{ticket_id}` | any (scoped) | Update Ticket |
| POST | `/api/v1/tickets/{ticket_id}/notes` | any (scoped) | Add Note |
| GET | `/api/v1/users/staff` | staff list; admin writes | Staff |
| POST | `/api/v1/users/staff` | staff list; admin writes | Create Staff |
| PATCH | `/api/v1/users/{user_id}` | staff list; admin writes | Set Active |
| GET | `/health` | public | Health |
| GET | `/ready` | public | Ready |

"Who" is a summary: *scoped* means customers see only their own records and staff see the tenant's. Exact guards are in `app/api/deps.py` and each router; the role matrix is tested in `tests/test_auth.py::test_role_restrictions`.

## Status codes of note
`POST /auth/register` 201, 409 duplicate email, 422 weak password. `POST /knowledge/documents` 202 (processing continues in the background; poll the document), 409 duplicate, 413 too large, 422 bad type. `POST /approvals/{id}/approve|reject` 409 if already decided or expired. `POST /conversations/{id}/messages` 409 if the conversation is closed, 403 if staff reply outside a handoff.
