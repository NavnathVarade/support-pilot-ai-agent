# System architecture

```mermaid
flowchart LR
  B[Browser: React SPA] -->|same origin, cookies| N[nginx]
  N -->|/api| A[FastAPI]
  A --> P[(PostgreSQL + pgvector)]
  A --> F[(Upload volume)]
  A --> G[LangGraph agent]
  G --> P
  G -->|provider interface| L[OpenAI or local mock]
  A -.optional.-> LF[Langfuse]
```

One deployable API (a modular monolith), one database, one static frontend. PostgreSQL holds business data, vectors and LangGraph checkpoints, so there is a single thing to back up apart from uploaded originals. See ADR-0001.

## Request path for a chat message
```mermaid
sequenceDiagram
  participant C as Browser
  participant API
  participant G as Agent graph
  participant DB
  C->>API: POST /conversations/{id}/messages (CSRF header)
  API->>API: authenticate, check ownership, rate limit
  API->>DB: store user message
  API->>G: run(user context from session)
  G->>G: select tool (LLM) then validate arguments
  G->>DB: execute tool scoped to tenant and customer
  G-->>C: SSE status and token events
  G->>DB: persist reply, citations, agent events
```

## Trust boundaries
1. Browser input is untrusted and validated by Pydantic.
2. LLM output is untrusted: tool names are allow-listed and arguments validated.
3. Retrieved document text is untrusted: the answering call has no tools, so injected instructions cannot act.
