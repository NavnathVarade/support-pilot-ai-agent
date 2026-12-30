# Error handling

## API
All failures use one shape: `{"error": {"code", "message", "details", "request_id"}}`.
- Domain errors (`AppError` subclasses in `core/errors.py`) carry their HTTP status: 401, 403, 404, 409, 413, 422, 429.
- Pydantic validation errors become 422 with `details: [{field, message}]`. Submitted values are never echoed.
- Framework `HTTPException` is wrapped into the same shape.
- Anything unexpected becomes a generic 500 whose cause is logged (exception type and code locations only, not the message) and tagged with the request ID so support can find it.
- Not-found and not-yours are indistinguishable (404).
- Database: `statement_timeout`/`lock_timeout` stop runaway queries; unique-constraint races (email, ticket key) are caught and turned into 409.

## Agent
| Failure | Behaviour |
|---|---|
| LLM timeout or outage | read-only calls retried (max 2 by the client); then a stored fallback reply with a human-handoff offer; run recorded as `error` |
| Invalid or unknown tool request | arguments rejected before execution → clarification; unknown tool → knowledge search |
| Read node raises | retried once by LangGraph |
| Write node raises (ticket, approval request) | **not retried**; customer sees the fallback; idempotency keys make a manual repeat safe |
| Duplicate client request | stored reply returned, graph not re-run |
| Decision recorded but execution interrupted | recovery loop completes it; execution is guarded by `executed_at` and row locks |
| Approved action no longer valid at execution (e.g. order shipped) | not applied; customer told it "could not be applied" with the reason |

## Ingestion
Failures set the document to `FAILED` with a short safe message (file-specific problems such as "no text could be extracted" are shown; unexpected errors show "Processing failed. Try re-indexing."). Re-index retries.

## Frontend
Axios errors are mapped by `errorOf` to a readable message (network failures included). Every data page shows an error state with a retry; a global error boundary catches render crashes; 401 triggers one refresh attempt, then sign-in.
