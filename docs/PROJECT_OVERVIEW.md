# Project overview

SupportPilot AI is a multi-tenant customer support platform. Customers chat with an AI assistant that answers from the company's own documents (with citations), looks up their orders and tickets, opens tickets, and escalates to people. Sensitive operations (refunds, cancellations, account changes) pause until an administrator approves them.

## Users
| Role | Goal |
|---|---|
| Customer | Get answers and fix problems without waiting |
| Support agent | Work the ticket queue, take over conversations |
| Administrator | Manage knowledge, approve sensitive actions, watch quality |

## Design stance
- **The LLM understands language; code makes decisions.** The model selects a tool and writes grounded answers. Eligibility, ownership and execution are plain Python.
- **Identity comes from the session, never from the model.** No tool accepts a customer or tenant ID.
- **Runs without an API key.** A deterministic mock provider covers development and CI. It is lexical, not intelligent; use OpenAI for real answer quality.

## Repository map
```
backend/    FastAPI, SQLAlchemy, Alembic, LangGraph, RAG
frontend/   React + TypeScript (Vite)
backend/eval/  Evaluation dataset, runner and RAGAS script
docs/       This documentation and ADRs
```

## Inspection report (Phase 0, 2026-12-08)
- Workspace: empty; no prior code to preserve.
- Tools found: Python 3.12.3 and 3.13, Node 22, npm 10, PostgreSQL 16 with pgvector 0.6.0 (apt), Docker 29 with Compose.
- Constraints: Docker Hub, the OpenAI API and the tiktoken download host are not reachable from the build workspace; package registries are. No OpenAI or Langfuse credentials.
