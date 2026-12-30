# Development roadmap

| Phase | Scope | Exit criterion | Status |
|---|---|---|---|
| 0 | Requirements, architecture, ADRs | Decisions documented | Done |
| 1 | Repository, tooling, health, DB | Backend, frontend and DB start | Done |
| 2 | Auth, roles, migrations, seed | Each role reaches only its functions | Done |
| 3 | Customers, orders, tickets, conversations | Non-AI platform works on real rows | Done |
| 4 | Ingestion, embeddings, retrieval, citations | Upload then cited answer | Done |
| 5 | LangGraph agent, tools, streaming | Authorized workflows complete | Done |
| 6 | Approvals, interrupts, handoff, audit | No sensitive action without approval | Done |
| 7 | Admin dashboard, analytics, tracing | Admin can monitor and manage | Done |
| 8 | Tests, evaluation, security, performance | No open critical/high findings | Done |
| 9 | Docker, CI/CD, production docs | Demonstrable from a clean checkout | Done |

## Definition of Done (every phase)
Requirements implemented and integrated; relevant tests run and passing or the blocker stated; security reviewed; docs updated; earlier features still pass; changes committed.

## Risk register
| ID | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | No OpenAI key at build time | Real-model behaviour unverified | Provider interface, mock, contract tests with a stubbed HTTP API |
| R2 | Docker Hub unreachable at build time | Images unverified | CI job builds and starts the stack; run before release |
| R3 | Prompt injection from documents or users | Unauthorized action | No tools in the answer call; server-side authorization; approvals |
| R4 | Cross-tenant leakage | Severe | `tenant_id` on every query; isolation tests |
| R5 | Duplicate sensitive execution | Financial loss | Row locks, unique constraints, `executed_at` |
| R6 | Fast-moving dependencies | Breakage | Pinned versions; CI |
| R7 | Mock scores differ from real embeddings | Wrong threshold in production | Per-provider threshold; run evaluation with the real provider |
