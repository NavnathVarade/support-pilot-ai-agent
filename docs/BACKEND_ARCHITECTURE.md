# Backend architecture

Python 3.12, FastAPI, Pydantic v2, synchronous SQLAlchemy 2 over psycopg 3, Alembic. See ADR-0003.

```
backend/app/
  main.py            app factory, middleware, error handlers, health, maintenance loop
  core/              config, security (Argon2id, JWT, CSRF), rate limiting, logging, errors
  db/                models.py (all tables), session.py
  schemas.py         request/response models (Pydantic)
  repositories/      base.py: tenant-scoped get, whitelisted pagination
  services/          auth, orders, tickets, conversations, approvals, analytics, audit, email, settings
  api/               deps.py (auth, roles, CSRF), serialize.py, v1/*.py routers
  ai/                provider interfaces, OpenAI adapter, offline mock
  rag/               loaders, chunking, ingestion, retrieval, rerank, citations
  agent/             state, tools, nodes, graph, runner
  observability/     agent event recorder, optional Langfuse tracing
  cli.py             seed, create-admin, recover
```

## Conventions
- **Transactions.** A request gets one session (`get_db`). Services `flush`; the router (or the node/tool executor) `commit`s once. Idempotent writes use `INSERT … ON CONFLICT DO NOTHING RETURNING` so concurrent repeats cannot create duplicates.
- **Errors.** Services raise `AppError` subclasses; one handler turns them into `{"error": {code, message, details, request_id}}`.
- **Pagination.** `page`, `page_size` (≤100), `sort` restricted to a per-endpoint whitelist (`-` prefix = descending), `q` search with LIKE wildcards escaped.
- **Validation.** Every request body is a Pydantic model with `extra="forbid"`; path IDs are UUID-typed.
- **Dependency injection.** FastAPI dependencies supply the session, current user and role checks (`Staff`, `Admin`).
- **Timeouts.** PostgreSQL `statement_timeout` 15 s and `lock_timeout` 10 s per connection; LLM client timeout 30 s with 2 bounded retries on calls that have no side effects.

## Background work
Document processing uses FastAPI background tasks and claims the row with an atomic `UPDATE … RETURNING`, so two workers cannot process the same document. Documents left PENDING or stuck PROCESSING by a restart are re-run by the maintenance loop. Approval recovery runs in the same loop. A multi-instance deployment runs this loop on every instance; the claims make that safe.
