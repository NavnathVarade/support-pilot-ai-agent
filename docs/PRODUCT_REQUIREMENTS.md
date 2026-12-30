# Product requirements

## Problem
Support teams answer the same policy and order questions repeatedly. Generic chatbots invent policies and cannot act safely on business systems.

## Goals
1. Resolve routine questions without a human, citing company documents.
2. Act on the customer's own data through controlled tools.
3. Never execute a sensitive action without verified human approval.
4. Hand over to a person with full context.

## Non-goals (v1)
Payment gateway integration (refunds and cancellations are recorded in this database only), voice, email/chat-channel ingestion, OCR of scanned PDFs, multi-language UI, billing.

## Success measures
Measured by `eval/run_eval.py` (retrieval precision/recall, citation validity, tool success, escalation correctness, latency). No production targets are claimed until real traffic exists.

## User stories
- As a customer I ask "What is your refund window?" and get an answer with a source I can inspect.
- As a customer I ask "Where is ORD-1001?" and see only my own order.
- As a customer I request a refund and learn the outcome after an admin reviews it.
- As an agent I pick up an escalated ticket, read the conversation and reply.
- As an admin I upload a policy document and see when it is searchable.
