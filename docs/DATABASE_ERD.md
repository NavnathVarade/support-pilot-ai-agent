# Database ERD

Every business table carries `tenant_id` (omitted from some boxes for readability).

```mermaid
erDiagram
  tenants ||--o{ users : has
  tenants ||--o{ documents : owns
  users ||--o| customers : "is (customers)"
  users ||--o{ refresh_tokens : holds
  users ||--o{ password_reset_tokens : requests
  customers ||--o{ orders : places
  orders ||--|{ order_items : contains
  orders ||--o| refunds : "at most one"
  customers ||--o{ conversations : starts
  conversations ||--o{ messages : contains
  customers ||--o{ tickets : opens
  conversations ||--o{ tickets : "escalates to"
  tickets ||--o{ ticket_notes : annotated
  documents ||--o{ document_chunks : split
  conversations ||--o{ approval_requests : raises
  conversations ||--o{ agent_events : records
  tenants ||--o{ audit_logs : records
```

`graph_checkpoints` from the requirements is realised as the tables owned by `langgraph-checkpoint-postgres` (`checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations`), created by an Alembic migration. Column-level detail is in `DATABASE_DESIGN.md`.
