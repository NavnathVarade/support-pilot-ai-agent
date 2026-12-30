# Testing strategy

## Suites (counts as of the final run)
| Suite | Tool | Count | Notes |
|---|---|---|---|
| Backend | pytest, real PostgreSQL + pgvector | 108 passed | tables truncated per test; no DB mocking |
| Frontend | vitest + Testing Library | 16 | forms, route guards, error states, chat |
| End-to-end | Playwright (Chromium) | 9 | login, chat → ticket, approval flow, role visibility; needs API on :8000 and Vite on :5173 |
| Static | ruff, mypy, eslint, `tsc --noEmit` | — | clean at the final run |

## What is covered
- **Auth**: register/login/refresh rotation, reuse detection, logout, CSRF and Origin rejection, rate limits, password reset, lockout-safe errors.
- **Authorization**: every endpoint against customer / agent / admin and cross-tenant / cross-customer access (404 expected).
- **Business logic**: orders, refund eligibility, tickets, SLA, conversations, optimistic concurrency.
- **RAG**: chunking, ingestion, duplicates, tenant isolation, thresholds, hybrid fusion, citations, upload limits (including chunked bodies without Content-Length).
- **Agent**: each tool path, tool arguments carrying no identity, injection attempts in messages and documents, fallbacks, idempotency, checkpoints.
- **Approvals**: pending/approved/rejected/expired, double decision, concurrent decisions, execution exactly once, recovery after interruption, executed-state guards.
- **Providers**: OpenAI adapter against a fake client (request shape, `store=False`, retries); mock determinism.

## What is not covered
- Real OpenAI responses (no key) and Langfuse (fake client only).
- Docker images and Compose were not built or run in this workspace; the CI `docker` job is the first verification.
- No load testing beyond `scripts/perf_check.py`; no browser matrix beyond Chromium; no accessibility audit tooling beyond label/role queries in tests.

## Running
```bash
# backend (needs Postgres with pgvector; TEST_DATABASE_URL)
cd backend && pytest -q --cov=app
ruff check . && mypy app
# frontend
cd frontend && npm run lint && npm run typecheck && npm test -- --run && npm run build
# e2e: start backend (uvicorn app.main:app) and `npm run dev`, seed with `python -m app.cli seed`
npx playwright test
```
The e2e tests mutate seeded data (e.g. refund ORD-1005), so run them against a freshly migrated and seeded database (`alembic downgrade base && alembic upgrade head && python -m app.cli seed`); a second run on the same data fails by design. At the final run all 9 passed twice on fresh seeds. If Playwright cannot find its browser, set `PW_CHROMIUM`.
Measured backend line coverage (`pytest --cov=app`, final run): **94%** (2930 statements, 172 missed; lowest areas include the SMTP path of `services/email.py` at 52%).
