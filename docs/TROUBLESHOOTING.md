# Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `/ready` returns 503 | database unreachable or migrations behind: run `alembic upgrade head` |
| `extension "vector" is not available` | use an image/server with pgvector (`pgvector/pgvector:pg16`) |
| Requests fail with 403 "origin not allowed" | the browser origin is not in `ALLOWED_ORIGINS` |
| Login works but next request is 401 / CSRF error | cookies dropped: `COOKIE_SECURE=true` over plain HTTP, or API and UI on different sites without the proxy |
| Backend refuses to start in production | weak/default `SECRET_KEY` or `COOKIE_SECURE=false` |
| Every answer is "I couldn't find that" | no indexed documents (check status in Knowledge base), threshold too high for the provider, or embeddings changed model without re-indexing |
| Document stuck in PROCESSING | worker was interrupted: `python -m app.cli recover` (also runs on startup/every 60 s) |
| Document FAILED "no text could be extracted" | scanned/image-only PDF; OCR is not implemented |
| Approval stays "approved" but not executed | run `python -m app.cli recover`; check logs for the run ID |
| Reset email never arrives | `SMTP_HOST` unset: in development read `var/outbox`; in production configure SMTP |
| `pytest` wipes my data | tests recreate the schema of `TEST_DATABASE_URL`; never point it at real data |
| tiktoken download fails offline | set `TIKTOKEN_CACHE_DIR` to a pre-populated cache |
| Playwright cannot find a browser | `npx playwright install chromium` or set `PW_CHROMIUM` |
| 413 on upload | file larger than `MAX_UPLOAD_MB` (enforced on bytes received, including chunked bodies) |
