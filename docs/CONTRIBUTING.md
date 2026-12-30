# Contributing

- Branch from `main`; one concern per pull request; keep docs in the same change as the code they describe.
- Before pushing: `ruff check . && ruff format . && mypy app && pytest` (backend), `npm run lint && npm run typecheck && npm test` (frontend). CI runs the same plus e2e, migration drift and evaluation.
- **Architecture rules** (reviewers will block violations): routers contain no business logic; every tenant-owned query goes through scoped repositories; agent tools take no identity arguments; the LLM never writes SQL; sensitive actions require a server-verified approval; no secrets or message text in logs.
- Schema changes need an Alembic migration (`alembic check` must pass). Significant decisions get an ADR in `docs/adr/`.
- New agent behaviour needs tests and, where it affects answers, an evaluation case. Do not tune the dataset to make failures disappear.
- Pin dependencies (exact versions) and say why a new one is needed.
- Commit messages: imperative summary line, body explains why.
- Never claim a test, deployment or measurement you did not run.
