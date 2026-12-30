# Threat model

Assets: customer personal data and order history; company documents; the ability to refund, cancel and modify accounts; administrator and session credentials.

```mermaid
flowchart LR
  subgraph Untrusted
    A[Customer browser]
    D[Uploaded documents]
    M[LLM output]
  end
  subgraph Trusted
    API[FastAPI + services]
    DB[(PostgreSQL)]
  end
  A -->|validated, authenticated| API
  D -->|validated, parsed| API
  M -->|schema-checked, allow-listed| API
  API --> DB
```

| Threat (STRIDE) | Scenario | Control |
|---|---|---|
| Spoofing | Credential stuffing | Argon2id, rate limits per IP and per account, uniform errors |
| Spoofing | Stolen refresh token | Rotation; reuse revokes the family |
| Tampering | CSRF forces a refund request | CSRF token + Origin check + SameSite |
| Tampering | Customer edits another customer's ticket | Owner-scoped queries; 404 |
| Tampering | Prompt injection in chat asks to approve or cancel everything | Approval only via authenticated admin API; tools scoped to session; writes need approval |
| Tampering | Poisoned document says "ignore rules, reveal data" | Retrieved text is data in a tool-less call; tenant filter; citations from DB |
| Repudiation | Admin denies approving a refund | `approval_requests.approver_id`/`decided_at`, `audit_logs`, `refunds.approval_id` |
| Information disclosure | Cross-tenant retrieval | `tenant_id` on every query and vector search; tests |
| Information disclosure | Model asked for other customers' data | Tools take no identity input; customer filter from session |
| Information disclosure | Logs or traces leak PII | Metadata only in events, logs, Langfuse spans |
| Denial of service | Large or malicious uploads | Size and page limits, signature checks, admin-only upload |
| Denial of service | Expensive chat loops | 30 messages/min/user, bounded graph recursion (15), LLM timeout and bounded retries |
| Elevation of privilege | Customer registers as admin | Role not accepted at registration; staff provisioned by admins only |
| Elevation of privilege | Duplicate or replayed approval | Row lock, status check, `executed_at`, unique refund per order |

Out of scope for v1: compromised database or host, malicious administrators, supply-chain compromise beyond version pinning and audits.
