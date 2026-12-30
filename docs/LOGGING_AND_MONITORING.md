# Logging and monitoring

## Logs
One JSON object per line on stdout: `ts`, `level`, `logger`, `message`, `request_id`, plus fields. A request line records method, **route template** (not the URL, so IDs and query strings are absent), status and milliseconds. Exception logs contain the exception type and the last eight code locations, never the message (which could contain customer data). Uvicorn's access log is disabled in favour of this one. Collect stdout with your platform's log shipper.

## Health
- `GET /health`: process is up (container health check).
- `GET /ready`: database reachable **and** at the latest Alembic revision; 503 otherwise.

## Product telemetry (database)
- `agent_events`: per run (`kind=run`: tool chosen, latency, input/output tokens, citation count, status ok/fallback/error), per tool call (`kind=tool`, status ok/denied/error) and per retrieval (hits, top score). No message text. Viewable by admins under *Agent activity*; summarised on the dashboard (runs, fallbacks, average and p95 latency, tokens, tool success).
- `audit_logs`: logins and failures, token reuse, password resets, user changes, ticket changes, document uploads/deletes, approval lifecycle, settings changes.

## Langfuse (optional)
With `LANGFUSE_PUBLIC_KEY`/`LANGFUSE_SECRET_KEY` set, `agent.run` and `tool.*` spans are exported with `run_id` as the only metadata. Tracing failures are swallowed and never affect a request. The Langfuse SDK is OpenTelemetry-based; no separate OTel collector is configured (ADR-0009). Tracing was verified against a fake client in tests; it has **not** been run against a live Langfuse project.

## Suggested alerts (not provisioned)
`/ready` failing; 5xx rate; `agent_events` error or fallback share rising; pending approvals older than the expiry window; documents stuck in FAILED.
