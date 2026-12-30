# Phase completion report

Status words are literal: **verified** = executed in the development workspace with the result stated; **unverified** = written but not run here.

| Phase | Delivered | Verification |
|---|---|---|
| 0 Requirements & architecture | Overview, PRD, FR/NFR, system architecture, ERD, roadmap, ADR-0001–0011 | reviewed; no execution |
| 1 Foundation | FastAPI app, config, logging, error shape, SQLAlchemy models, Alembic, `/health`, `/ready`, Vite/React shell | verified: app starts, migrations apply, tests |
| 2 Auth & RBAC | Cookie JWT + rotating refresh families, CSRF + Origin, Argon2id, rate limits, reset flow, roles, seed/CLI | verified: auth and authorization tests |
| 3 Business domain | Customers, orders, tickets, conversations, SLA, scoped repositories | verified: tests |
| 4 RAG | Loaders, tiktoken + RecursiveCharacterTextSplitter, OpenAI embeddings behind an interface, pgvector HNSW cosine, hybrid RRF, tenant filter, citations, rerank interface | verified with mock embeddings and real Postgres/pgvector; **OpenAI embeddings and BGE reranker not run** (no key / model download) |
| 5 Agent | LangGraph graph, tool router, templates, streaming, Postgres checkpoints | verified with mock provider; OpenAI adapter verified against a fake client only |
| 6 Approvals & handoff | `interrupt()`-based approval, server-side decision re-read, exactly-once execution, recovery, audit | verified: approval, concurrency and recovery tests |
| 7 Admin & observability | Dashboard analytics, agent events, audit view, settings, optional Langfuse | verified: tests; Langfuse **not** run against a live project |
| 8 Test, evaluation, security | 108 backend tests, 16 unit, 9 e2e; 60-case eval; RAGAS (non-LLM metrics); perf script; security review incl. chunked-upload fix | verified (see TESTING_STRATEGY.md, EVALUATION_STRATEGY.md) |
| 9 Packaging & docs | Dockerfiles, compose, nginx, GitHub Actions CI, full documentation set | **Docker build/run and CI unverified here** |

## Known limitations
Mock provider misses paraphrases (eval C016, C024); real-model quality and LLM-judged faithfulness unmeasured; no MFA; no automated retention/erasure; documents parsed in-process; duplicate-email disclosure on registration; open sign-up via `tenant_slug`; single-replica topology only tested; uploads on local disk. Details: SECURITY.md, PRIVACY_AND_DATA_HANDLING.md, DEPLOYMENT.md.
