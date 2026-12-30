# ADR-0005: A single explicit LangGraph state machine

- **Status:** Accepted
- **Date:** 2026-12-08

## Context
The agent must route between tools, pause for approval and resume after restarts.

## Problem
How is behaviour orchestrated?

## Decision
One `StateGraph` with typed state and conditional edges. The model chooses a tool (function calling); Python validates and executes it. Business replies are templates built from tool results; the model writes text only for knowledge answers. Checkpoints use `PostgresSaver`. Each customer turn is its own thread, so a pending approval does not block the conversation; conversation memory is the persisted message history.

## Alternatives considered
- ReAct loop (`create_react_agent`): flexible but unbounded and harder to prove safe.
- Multi-agent supervisor: unnecessary here.
- Hand-written state machine: would reimplement interrupts and checkpointing.

## Consequences
Predictable and testable. New capabilities need a node and a route.

## Risks
One tool per turn: compound requests are handled one at a time.

## References
https://docs.langchain.com/oss/python/langgraph/overview
