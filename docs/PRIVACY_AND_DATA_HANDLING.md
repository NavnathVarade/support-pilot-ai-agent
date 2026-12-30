# Privacy and data handling

## Data stored
| Data | Where | Retention in v1 |
|---|---|---|
| Name, email, phone, company | `users`, `customers` | until the account is removed by an operator |
| Password | Argon2id hash only | — |
| Conversations and messages | `messages` | indefinite (no automatic purge) |
| Orders, tickets, internal notes | respective tables | indefinite |
| Uploaded documents and passages | `uploads` volume, `documents`, `document_chunks` | until an admin deletes them |
| Agent run metadata | `agent_events` | indefinite; **no message text** |
| Audit log | `audit_logs` | indefinite |

There is no automated retention job, data export or erasure workflow yet; operators must do these with SQL. This is a gap to close before handling regulated data.

## Data sent to third parties
When `AI_PROVIDER=openai`: the customer's message and recent history (last 10 messages, 1,500 characters each) go to OpenAI for tool selection; the question, history and retrieved passages go to OpenAI for answering; document passages go to OpenAI for embeddings. Requests set `store=false`. Tool results (order details) are **not** sent to the model: replies about orders and tickets are built by code. Customer identity fields are never in prompts. With Langfuse enabled, only run IDs, tool names and timings are sent.
With the mock provider nothing leaves the server.

## Controls
- Tenant isolation on every query; customers see only their own records.
- No message content or exception text in logs; validation errors do not echo values.
- Reset tokens and refresh tokens are stored hashed.
- Demo data is fictional and refused in production (`seed` exits when `ENVIRONMENT=production`).
- Review OpenAI's data-processing terms and your own obligations (GDPR, DPDP, etc.) before production use.
