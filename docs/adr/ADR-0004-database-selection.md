# ADR-0004: PostgreSQL 16 for relational data, vectors and checkpoints

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The product needs transactions, constraints and vector search.

## Problem
One database or several?

## Decision
PostgreSQL with pgvector. Constraints (unique refund per order, unique idempotency keys) are part of the safety design. UUID primary keys.

## Alternatives considered
- PostgreSQL plus a dedicated vector store: two systems to secure, back up and keep consistent.
- MongoDB Atlas: weaker fit for relational invariants.

## Consequences
Deleting a document removes its vectors in the same transaction.

## Risks
Vector workload shares resources with OLTP.

## References
https://www.postgresql.org/docs/16/ , https://github.com/pgvector/pgvector
