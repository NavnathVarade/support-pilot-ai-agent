# ADR-0009: JSON logs, agent event table, optional Langfuse

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
Operators need to know what the agent did without leaking customer data.

## Problem
What is recorded and where?

## Decision
Structured JSON logs with request IDs; `agent_events` rows (node, tool, status, latency, tokens) without message text; `audit_logs` for security-relevant actions; optional Langfuse spans (metadata only) when keys are configured. Langfuse's SDK is OpenTelemetry-based, so no separate OTel wiring in v1.

## Alternatives considered
- Full OTel collector with Prometheus/Grafana: valuable at scale, extra services now.
- Sentry: easy to add; not required.

## Consequences
Admin UI works with no external service.

## Risks
No alerting out of the box.

## References
https://langfuse.com/docs
