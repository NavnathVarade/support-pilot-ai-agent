# Environment variables

Read by `backend/app/core/config.py` (Pydantic Settings; names are case-insensitive). Copy `.env.example` to `.env`. In Docker Compose, `DATABASE_URL` is assembled from the `POSTGRES_*` variables.

| Variable | Default | Meaning |
|---|---|---|
| `ENVIRONMENT` | `development` | `development`, `test`, `production`. Production enforces a strong `SECRET_KEY` and `COOKIE_SECURE=true`, hides API docs, refuses demo seeding. |
| `DATABASE_URL` | `postgresql+psycopg://sp:sp@localhost:5432/supportpilot` | SQLAlchemy URL (psycopg 3) |
| `SECRET_KEY` | dev value | signs JWTs and CSRF tokens; ≥32 random characters in production |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://localhost:8080` | accepted `Origin` values for unsafe requests |
| `FRONTEND_URL` | `http://localhost:5173` | base for password-reset links |
| `COOKIE_SECURE` | `false` | `Secure` flag on cookies; required over HTTPS |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` / `PASSWORD_RESET_MINUTES` | 15 / 14 / 30 | token lifetimes |
| `DEFAULT_TENANT_SLUG` | `acme` | organisation used when registration omits one |
| `RATE_LIMIT_ENABLED` | `true` | turn off only for tests and load runs |
| `TRUST_PROXY_HEADERS` | `false` | trust `X-Real-IP` from nginx for client IPs (set `true` only behind it) |
| `AI_PROVIDER` | `auto` | `auto` (OpenAI if a key is set, else mock), `openai`, `mock` |
| `OPENAI_API_KEY` | — | secret |
| `OPENAI_BASE_URL` | — | for gateways or compatible servers |
| `CHAT_MODEL` | `gpt-6-luna` | chat model name (not hard-coded elsewhere) |
| `CHAT_REASONING_EFFORT` | `low` | sent as `reasoning.effort`; set empty for models without reasoning |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | embedding model |
| `EMBEDDING_DIMENSIONS` | `1536` | must equal the `vector(1536)` column; changing needs a migration |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | 30 / 2 | client timeout and bounded retries (read-only calls) |
| `UPLOAD_DIR` / `OUTBOX_DIR` | `var/uploads` / `var/outbox` | stored originals; dev email files when SMTP is unset |
| `MAX_UPLOAD_MB` / `MAX_PDF_PAGES` | 10 / 500 | upload limits |
| `CHUNK_SIZE_TOKENS` / `CHUNK_OVERLAP_TOKENS` | 400 / 60 | splitter settings (overlap must be smaller than size) |
| `RAG_TOP_K` / `RAG_CANDIDATES` | 4 / 20 | passages returned / candidates per search leg |
| `RAG_MIN_SCORE` | provider default | cosine similarity floor (0.30 OpenAI, 0.09 mock) |
| `RAG_HYBRID` | `true` | fuse vector and full-text search |
| `RERANKER` / `RERANKER_MODEL` | `none` / `BAAI/bge-reranker-base` | optional cross-encoder (`uv pip install -r requirements-rerank.txt`) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | unset / 587 | password-reset email (STARTTLS). Unset in production means reset emails are **not sent**. |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | unset | enable Langfuse tracing |
| `LOG_LEVEL` | `INFO` | |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `HTTP_PORT` | — | Docker Compose only |

Tests use `TEST_DATABASE_URL` (default `…/supportpilot_test`). **The test suite drops and recreates the `public` schema of that database.**
