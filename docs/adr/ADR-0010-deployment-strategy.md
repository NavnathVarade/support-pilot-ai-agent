# ADR-0010: Docker Compose with an nginx front door

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
No cloud credentials or target platform were provided.

## Problem
How is the system packaged?

## Decision
Compose services: `db` (pgvector/pgvector:pg16), one-shot `migrate`, `backend` (non-root), `frontend` (nginx serving the SPA and proxying `/api`). Production overrides require explicit secrets and TLS in front.

## Alternatives considered
- Kubernetes: unwarranted at this size.
- PaaS (Render, Fly, Railway) plus managed Postgres: good next step; must support pgvector.

## Consequences
The same artifacts run locally and on a single VM.

## Risks
Single node means downtime during upgrades.

## References
https://docs.docker.com/compose/
