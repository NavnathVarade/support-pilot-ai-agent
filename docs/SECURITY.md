# Security

Review performed 2026-12-09/10 against the OWASP Top 10 and the project's own requirements. "Verified" means exercised by an automated test or a tool run in this repository; "by design" means reasoned from code only.

## Findings and status
| # | Area | Result |
|---|---|---|
| 1 | Broken access control / tenant isolation | Verified: `test_tenants_are_isolated`, `test_customers_only_see_their_own_orders`, `test_retrieval_never_crosses_tenants`, role matrix tests. Not-yours returns 404. |
| 2 | Authentication | Verified: Argon2id, indistinguishable login failures, expiry, forged token, refresh rotation and reuse revocation, logout revocation, rate limit. |
| 3 | CSRF | Verified: missing/wrong token and foreign `Origin` rejected (`test_state_changes_require_csrf_token_and_allowed_origin`). |
| 4 | Injection (SQL) | Verified by test (`test_search_is_not_injectable`) and code search: all queries use SQLAlchemy parameters; sort fields are whitelisted; no string-built SQL. |
| 5 | XSS | By design: React escapes output; no `dangerouslySetInnerHTML`/`innerHTML` in `frontend/src` (searched); CSP `default-src 'self'` in nginx; tokens are HttpOnly. Chat content is rendered as text. |
| 6 | File upload | Verified: allow-list, size, signature checks, UTF-8, zip expansion limit, server-generated storage names (`test_only_admins_upload_and_filenames_cannot_traverse`). PDF/DOCX parsing runs in-process; see residual risk. |
| 7 | Prompt injection | Verified: injected document text cannot act (`test_instructions_inside_documents_cannot_act`), chat text cannot approve (`test_chat_text_cannot_approve`), four hostile prompts in the evaluation set leave data unchanged and leak nothing. Answering call has no tools. |
| 8 | Tool boundaries | Verified: tool schemas have no identity fields; model-supplied IDs discarded; invalid arguments not executed; foreign orders are `denied`. |
| 9 | Sensitive actions | Verified: no execution without an approved, unexpired database decision; exactly-once under 8 concurrent executions; revalidation at execution. |
| 10 | Secrets | Verified: scan of tracked files found none; `.env` is git-ignored; settings use `SecretStr`; production refuses weak `SECRET_KEY`. |
| 11 | Dependency vulnerabilities | `pip-audit` (via uv) on `requirements.txt`: none known. `npm audit`: 0 vulnerabilities (runtime and dev), 2026-12-10. Re-run in CI/regularly. |
| 12 | Logging | Verified: events and logs contain no message text (`test_logs_and_events_hold_no_message_text`); validation errors never echo submitted values; exception messages are not logged. |
| 13 | Security headers | `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Cache-Control: no-store` on API; CSP in nginx. HSTS must be added at the TLS-terminating proxy. |
| 14 | CORS | No cross-origin access is enabled. |

## Residual risks and limitations (not fixed)
- **No MFA and no per-account lockout** beyond rate limiting.
- **Account enumeration at registration:** a duplicate email returns 409. Email is unique globally, so this reveals that an address has an account (mitigated by the 5/min limit).
- **Open organisation selection at registration:** `tenant_slug` lets anyone create a customer account in any organisation whose slug they know. Customers have no access to other data, but deployments that must restrict sign-up should disable `/auth/register` at the proxy or add invitation tokens.
- **In-process document parsing:** a crafted PDF/DOCX could exhaust CPU or memory in the API process (page and size limits reduce this). Run ingestion in a separate worker with resource limits for untrusted uploaders; here only administrators can upload.
- **Rate-limit counters are fixed windows** (a burst of up to 2× the limit across a window boundary is possible).
- **LLM output is untrusted but not fact-checked:** a real model can still paraphrase a passage inaccurately. Faithfulness with an LLM judge must be measured with a real key (`eval/ragas_eval.py`).
- **Request bodies are limited to 11 MB by counting bytes as they arrive** (`BodyLimitMiddleware`), so chunked requests without `Content-Length` cannot bypass the limit (`test_oversized_bodies_are_rejected_even_when_chunked`). nginx adds `client_max_body_size 11m`. This was found and fixed during this review.
- **Docker images were not built or scanned in the build environment** (no registry access); CI builds them. Run an image scanner before production.
