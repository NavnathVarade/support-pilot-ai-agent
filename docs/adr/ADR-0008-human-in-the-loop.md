# ADR-0008: LangGraph interrupt with database-enforced exactly-once execution

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Refunds, cancellations and account changes must be approved by an administrator.

## Problem
How do we pause, resume and avoid double execution?

## Decision
The graph writes an `approval_requests` row, then calls `interrupt()`. A decision is committed first (row lock, status must be PENDING), then the graph is resumed. The execution node ignores the resume payload and re-reads the row under `FOR UPDATE`, re-validates eligibility and sets `executed_at` in the same transaction as the effect. A recovery routine resumes decided-but-unfinished approvals at startup.

## Alternatives considered
- Plain status column with a job runner: simpler, loses conversational continuation and was not what the brief asked.
- Temporal: durable workflows, heavy extra infrastructure.

## Consequences
Exactly-once for effects inside this database.

## Risks
An external payment API would need its own idempotency key (the approval ID is suitable).

## References
https://docs.langchain.com/oss/python/langgraph/interrupts
