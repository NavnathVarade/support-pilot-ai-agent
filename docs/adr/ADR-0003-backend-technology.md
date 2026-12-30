# ADR-0003: Python 3.12, FastAPI, synchronous SQLAlchemy 2

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
LangGraph, tokenizers and document parsers are Python libraries.

## Problem
Async or sync data access?

## Decision
FastAPI with Pydantic v2 and synchronous SQLAlchemy 2 over psycopg 3. FastAPI runs sync endpoints in a thread pool, which is enough for this scale and avoids async/sync mixing inside graph nodes and parsers.

## Alternatives considered
- Async SQLAlchemy: higher concurrency ceiling, more complexity.
- Django: strong admin, weaker fit for typed APIs and streaming.

## Consequences
Straightforward code and tests. Each in-flight chat occupies a worker thread.

## Risks
Thread pool saturation under many slow LLM calls; scale with more uvicorn workers.

## References
https://fastapi.tiangolo.com/async/
