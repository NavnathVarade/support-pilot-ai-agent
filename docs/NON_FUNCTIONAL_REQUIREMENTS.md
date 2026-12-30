# Non-functional requirements

| Area | Requirement |
|---|---|
| Security | Argon2id hashes; HttpOnly cookies; CSRF protection; rate limits; tenant isolation on every query; no secrets in code or logs |
| Reliability | LLM calls have a timeout and bounded retries; writes are never blindly retried; approval workflows survive restarts |
| Maintainability | Typed Python and strict TypeScript; layered modules; pinned dependencies; Alembic for every schema change |
| Portability | `docker compose up` for the whole stack; all configuration from environment variables |
| Observability | JSON logs with request IDs, health and readiness endpoints, agent event log, optional Langfuse |
| Accessibility | Semantic HTML, labelled controls, keyboard operable dialogs, visible focus |
| Performance | Paginated lists (max 100); indexed tenant filters; HNSW vector index. Measured results are in `EVALUATION_STRATEGY.md`. |
