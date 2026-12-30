# AI agent architecture

## Principle
**The model chooses; code decides.** The LLM is used for (1) picking one tool for a customer message and (2) writing a grounded answer from retrieved passages. Everything with consequences (ownership, eligibility, creating records, executing approved actions) is deterministic Python. Business replies (order status, ticket created, refund eligible) are templates filled from tool results, so the model cannot misstate them.

## Provider interface (`app/ai`)
`ChatProvider.select_tool(...)` and `stream_answer(...)`; `EmbeddingProvider.embed(...)`. Implementations: `OpenAIChat` / `OpenAIEmbeddings` (Responses API, `store=False`, model names from settings) and `MockChat` / `MockEmbeddings` (offline, deterministic, lexical). `AI_PROVIDER=auto` selects OpenAI when `OPENAI_API_KEY` is set.

## Tools
| Tool | Effect | Notes |
|---|---|---|
| `get_customer_details` | read | the signed-in customer only |
| `get_order_status`, `get_order_history` | read | scoped by tenant and customer |
| `get_ticket_status` | read | scoped |
| `check_refund_eligibility` | read | rules in `services/orders.py` |
| `create_support_ticket` | write | idempotency key = customer message ID |
| `request_human_support` | write | one escalated ticket per episode |
| *(graph, not model-executed)* refund, cancellation, account update | request approval | never executes directly |

Argument schemas contain **no** customer, user or tenant fields. `ToolContext` is built from the session by the runner. Extra keys the model invents are discarded (`extra="ignore"`), and invalid arguments end the turn with a clarifying reply rather than a guess. Unknown tool names fall back to knowledge search.

## Safety properties (each covered by tests)
1. A model-chosen order number that is not the customer's returns "not found" and is logged as `denied`.
2. The answering call has no tools; document text is wrapped in `<source>` tags and treated as data.
3. Citations are rebuilt from database rows; `[n]` markers that do not match a retrieved passage are removed.
4. If the model returns the `INSUFFICIENT_CONTEXT` sentinel, cites nothing, or retrieval is empty, the customer gets the fixed "not enough information" reply and an offer of a human.
5. Writes are never retried automatically; read nodes retry once.
6. Chat text can never approve anything: only `POST /approvals/{id}/approve` by an authenticated administrator changes an approval.

## Known limits
One tool per message (compound requests are handled one at a time). The mock provider is a keyword router and misses paraphrases a real model handles; see `EVALUATION_STRATEGY.md`.
