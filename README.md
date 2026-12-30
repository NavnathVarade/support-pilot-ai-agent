# SupportPilot AI

Multi-tenant AI customer-support platform. Customers chat with an agent that answers from the organisation's own documents (with citations), looks up orders and tickets, and requests approval from staff before sensitive actions such as refunds. Staff handle tickets and approvals; admins manage users, knowledge, settings and analytics.

**Stack:** FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL + pgvector (HNSW, cosine) · LangGraph (Postgres checkpoints, human-in-the-loop) · OpenAI `text-embedding-3-small` behind a provider interface · tiktoken + LangChain `RecursiveCharacterTextSplitter` · optional BGE reranker · React + TypeScript + Vite + Tailwind · Docker · GitHub Actions.


## Project Demo

Explore the agent in action.

https://github.com/user-attachments/assets/2b74cd35-d864-4ddc-8646-a14efd8f7e7a

## Quick start
```bash
cp .env.example .env            # set POSTGRES_PASSWORD and SECRET_KEY
docker compose up --build -d    # then: docker compose exec backend python -m app.cli seed
# UI: http://localhost:8080   demo login: priya@acme.example.com / DemoPass123!
```
Full instructions (Docker, native with uv, verification, real-model check, GitHub publishing): **[SETUP_AND_RUN.md](SETUP_AND_RUN.md)**; development details: [docs/LOCAL_DEVELOPMENT.md](docs/LOCAL_DEVELOPMENT.md). With no `OPENAI_API_KEY`, an offline rule-based mock provider is used.

## Honest status
- Backend: 108 tests pass against real Postgres; ruff and mypy clean. Frontend: 16 unit tests, 9 Playwright tests, lint/typecheck/build clean (as of the final run).
- Evaluation (mock provider): 58/60 custom cases; see [docs/EVALUATION_STRATEGY.md](docs/EVALUATION_STRATEGY.md). **Real-model quality has not been measured** (no API key was available).
- **Docker images, Compose and the CI workflow have not been run in the development environment**; the CI `docker` job is their first test.
- No production deployment exists. Known gaps (MFA, retention automation, etc.): [docs/PHASE_COMPLETION_REPORT.md](docs/PHASE_COMPLETION_REPORT.md).

## Documentation
Full index: [docs/README.md](docs/README.md). Security model: [docs/SECURITY.md](docs/SECURITY.md).

Licensed under MIT ([LICENSE](LICENSE)). Demo data is fictional. Never commit `.env`.
