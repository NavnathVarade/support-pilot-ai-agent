# Docker guide

> **Verification status:** the Dockerfiles and `docker-compose.yml` were written and reviewed but **could not be built or run in the workspace where this project was developed** (no Docker daemon). The CI `docker` job builds the images, starts the stack and smoke-tests it through nginx; treat that job, or your own first run, as the real verification.

## Services
| Service | Image | Role |
|---|---|---|
| `db` | `pgvector/pgvector:pg16` | PostgreSQL + pgvector, volume `pgdata` |
| `migrate` | backend image | runs `alembic upgrade head`, then exits |
| `backend` | `backend/Dockerfile` (single stage, non-root user) | uvicorn on 8000 (internal only) |
| `frontend` | `frontend/Dockerfile` (Node build stage, then nginx) | serves the SPA on 8080 and proxies `/api` (so cookies are same-origin) |

## Run
```bash
cp .env.example .env     # set POSTGRES_PASSWORD, SECRET_KEY (compose refuses to start without a password)
docker compose up --build -d
docker compose exec backend python -m app.cli seed          # optional demo data
open http://localhost:8080
```
Create an administrator: `docker compose exec backend python -m app.cli create-admin --email you@example.com --name "You"`.

Stop: `docker compose down` (add `-v` to delete the database and uploads).

## Notes
- Only the frontend publishes a port. The database and API are reachable only on the compose network.
- The backend runs as a non-root user; uploads and the email outbox live in the `uploads` volume.
- `TRUST_PROXY_HEADERS=true` is set in compose because nginx sets `X-Real-IP`. Do not enable it when the API is directly exposed.
- Logs: `docker compose logs -f backend` (JSON lines).
