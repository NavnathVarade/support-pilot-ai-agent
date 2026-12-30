# Application architecture

## Layers and dependency direction

```mermaid
flowchart TB
  UI[React pages] --> API[FastAPI routers app/api/v1]
  API --> SVC[Services app/services]
  API --> RUN[Agent runner app/agent/runner]
  RUN --> GRAPH[LangGraph nodes app/agent]
  GRAPH --> TOOLS[Tools app/agent/tools]
  GRAPH --> RAG[RAG app/rag]
  GRAPH --> AI[Provider interfaces app/ai]
  TOOLS --> SVC
  SVC --> DB[(SQLAlchemy models app/db)]
  RAG --> DB
```

Routers parse and authorize requests and call services. Services own business rules and transactions. The agent calls the same services as the REST API, so a rule such as refund eligibility exists in exactly one place (`app/services/orders.py`).

## Main flows
| Flow | Entry | Core code |
|---|---|---|
| Sign in | `POST /auth/login` | `services/auth.py`, `core/security.py` |
| Chat turn | `POST /conversations/{id}/messages` | `agent/runner.py`, `agent/graph.py`, `agent/nodes.py` |
| Approval | `POST /approvals/{id}/approve` | `services/approvals.py`, `agent/runner.resume` |
| Document upload | `POST /knowledge/documents` | `rag/ingestion.py` (background task) |
| Maintenance | startup loop, every 60 s | `runner.recover_workflows`, `ingestion.recover_interrupted` |

## Tenancy
Every business table has `tenant_id`. `repositories.base.get_scoped` fetches by id **and** tenant (and owner for customers); a row in another tenant is reported as not found. Customer endpoints additionally filter by the customer ID derived from the session.

## Roles
`CUSTOMER` uses the customer app. `SUPPORT_AGENT` works tickets, customers, handed-off conversations and reads knowledge. `ADMIN` has everything plus approvals, uploads, analytics, settings and staff management.
