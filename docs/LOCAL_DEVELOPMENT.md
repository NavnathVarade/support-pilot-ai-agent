# Local development

Prerequisites: [uv](https://docs.astral.sh/uv/) (installs Python 3.12 itself), Node 22+, PostgreSQL 16 with the `pgvector` extension (the easiest source is `docker run -d -p 5432:5432 -e POSTGRES_USER=sp -e POSTGRES_PASSWORD=sp -e POSTGRES_DB=supportpilot pgvector/pgvector:pg16`).

```bash
# backend
cd backend
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -r requirements-dev.txt
cp ../.env.example ../.env            # adjust DATABASE_URL to your Postgres
alembic upgrade head
python -m app.cli seed                # fictional demo org, users, orders, policy documents
uvicorn app.main:app --reload --port 8000

# frontend (second terminal)
cd frontend
npm ci
npm run dev                           # http://localhost:5173, /api proxied to :8000
```

Without `OPENAI_API_KEY` the offline mock provider answers (rule-based; fine for developing the product, not representative of model quality). Add a key and set `AI_PROVIDER=openai` to use the real provider.

`seed` creates fictional demo accounts (all with the documented demo password `DemoPass123!`, see `app/cli.py`); never use it on a shared or internet-facing system. It refuses to run when `ENVIRONMENT=production`. Create a real administrator with `python -m app.cli create-admin --email … --name …` (prompts for the password, or reads `ADMIN_PASSWORD`).

Useful commands
| Task | Command |
|---|---|
| New migration | `alembic revision --autogenerate -m "…"` (then review it; `alembic check` must pass) |
| Backend tests | `pytest -q` (needs `supportpilot_test` database; **schema is dropped and recreated**) |
| Lint / types | `ruff check . && ruff format . && mypy app` |
| Frontend checks | `npm run lint && npm run typecheck && npm test` |
| E2E | start API and Vite, then `npm run e2e` (`PW_CHROMIUM=/path/to/chromium` to use an existing browser) |
| Finish interrupted workflows | `python -m app.cli recover` |
| Evaluation | `python -m eval.run_eval` |

Emails: with `SMTP_HOST` unset, outgoing mail (password reset) is written to `OUTBOX_DIR` (`backend/var/outbox`).
