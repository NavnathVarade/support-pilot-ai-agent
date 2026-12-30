# ADR-0001: Modular monolith in one repository

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
A small team (or one engineer) builds and operates the product. Business data, vectors and workflow state are closely related.

## Problem
How should the system be decomposed?

## Decision
One FastAPI application with layered modules (api, services, repositories, agent, rag, ai), one React SPA, one PostgreSQL. Dependencies point inward: routers call services; services own transactions.

## Alternatives considered
- Microservices (separate agent, ingestion, API): independent scaling, but distributed transactions around approvals and far more operations.
- Next.js full stack: one language, but the required AI tooling is Python.

## Consequences
Simple to run and test. Ingestion runs in-process, so very large uploads compete with request handling.

## Risks
Module boundaries can erode; reviews must keep routers thin.

## References
https://fastapi.tiangolo.com/tutorial/bigger-applications/
