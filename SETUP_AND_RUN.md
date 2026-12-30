# Setup and run

Two ways to run SupportPilot AI: **Docker Compose** (everything in containers) or **native** (uv + npm, Postgres in Docker). Python tooling is [uv](https://docs.astral.sh/uv/) throughout; pip is not used.

## 0. Prerequisites
| Tool | Version | Needed for |
|---|---|---|
| Docker + Compose | recent | Compose route, or just Postgres for the native route |
| uv | ≥ 0.5 (`curl -LsSf https://astral.sh/uv/install.sh \| sh`) | native route (uv also installs Python 3.12 for you) |
| Node | 22+ | native route |

## 1. Configure
```bash
cp .env.example .env
```
Edit `.env`:
- `POSTGRES_PASSWORD`: any strong value (Compose refuses to start without it).
- `SECRET_KEY`: `python3 -c "import secrets;print(secrets.token_urlsafe(48))"`.
- Optional, for the real model:
  ```dotenv
  AI_PROVIDER=openai
  OPENAI_API_KEY=sk-...
  CHAT_MODEL=gpt-6-luna            # any model your key can use
  EMBEDDING_MODEL=text-embedding-3-small
  # OPENAI_BASE_URL=https://api.openai.com/v1   # or another OpenAI-compatible endpoint
  ```
  Variable names are the ones in [docs/ENVIRONMENT_VARIABLES.md](docs/ENVIRONMENT_VARIABLES.md); names such as `LLM_API_KEY` / `LLM_MODEL` are **not** read. Leave `OPENAI_API_KEY` empty to use the offline mock provider.

`.env` is git-ignored. Never commit it or paste keys into issues or chat.

## 2a. Run with Docker Compose
```bash
docker compose up --build -d
docker compose exec backend python -m app.cli seed      # demo data (fictional; not for production)
```
Open http://localhost:8080. Demo logins (password `DemoPass123!`): `priya@acme.example.com` (customer), `agent@acme.example.com` (support agent), `admin@acme.example.com` (admin).
Stop with `docker compose down` (`-v` also deletes data). More: [docs/DOCKER_GUIDE.md](docs/DOCKER_GUIDE.md).

## 2b. Run natively
```bash
make db                      # Postgres 16 + pgvector in Docker (user/password/db: sp/sp/supportpilot)
make testdbs                 # supportpilot_test + supportpilot_eval (only needed to run tests/eval)
make setup                   # uv venv + locked installs, npm ci
export DATABASE_URL=postgresql+psycopg://sp:sp@localhost:5432/supportpilot   # or put it in .env
make migrate seed
make api                     # terminal 1: http://localhost:8000  (docs at /docs in development)
make web                     # terminal 2: http://localhost:5173
```
Without `make`, the commands are in the Makefile (`uv venv`, `uv pip install -r requirements-dev.txt`, `alembic upgrade head`, …).

## 3. Verify it works
```bash
curl -s localhost:8000/ready          # {"status":"ready","ai_provider":"mock"|"openai"} 
make lint test                        # ruff, mypy, pytest (108), eslint, tsc, vitest (16)
# browser tests need API :8000 + web :5173 running and a FRESH seed:
cd backend && uv run --no-sync alembic downgrade base && uv run --no-sync alembic upgrade head && uv run --no-sync python -m app.cli seed
make e2e                              # 9 Playwright tests (PW_CHROMIUM=/path/to/chromium if its browser is missing)
```

## 4. Check the real OpenAI model cheaply
With the key in `.env` (or exported) and `AI_PROVIDER=openai`:
```bash
cd backend
uv run --no-sync python -m eval.run_eval --provider openai --limit 10
```
This runs 10 of the 60 evaluation cases against a throwaway database (`supportpilot_eval`, created by CI's recipe or `createdb`): roughly 20–30 model calls plus one embedding batch, which is a small cost. Start with `--limit 5` if you want even less. It overwrites `eval/results/latest.*`; commit those only if you want the real-model numbers recorded (they replace the mock numbers). The full run is `--limit 0` (all 60 cases) and costs several times more.

> **Not yet verified:** the project's OpenAI path has only been tested against a fake client. The development sandbox could not reach api.openai.com, so the live check above is the first real test. Report any failure with the log lines (never the key).

## 5. Production
Follow [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): HTTPS in front, `ENVIRONMENT=production`, `COOKIE_SECURE=true`, real `SECRET_KEY`, SMTP, backups, `create-admin` instead of `seed`.

## 6. Publish to GitHub
```bash
git remote add origin git@github.com:<you>/<repo>.git
git push -u origin main
```
Then in the repository settings: enable branch protection on `main` requiring the CI jobs; turn on Dependabot alerts and secret scanning; add `OPENAI_API_KEY` as an Actions secret only if you later add a live-evaluation job. CI (`.github/workflows/ci.yml`) runs lint, types, tests, migration drift, evaluation, e2e and a Docker build/smoke test; **its first run is the first verification of the Docker job**.

If a key was ever pasted somewhere public or shared (chat, issue, commit), revoke it in the OpenAI dashboard and issue a new one.
