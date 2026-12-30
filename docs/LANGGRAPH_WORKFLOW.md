# LangGraph workflow

State is a typed dict (`agent/state.py`): identity fields set by the server, the message and recent history, conversation context, chosen tool and validated arguments, retrieved sources, reply, citations, metadata, token counts.

```mermaid
flowchart TD
  S([START]) --> C[classify_intent]
  C -->|search_knowledge_base| RK[retrieve_knowledge]
  C -->|get_customer_details| CC[check_customer]
  C -->|order tools| CO[check_order]
  C -->|create_support_ticket| CT[create_ticket]
  C -->|get_ticket_status| CK[check_ticket]
  C -->|check_refund / request_refund| CR[check_refund_eligibility]
  C -->|cancel / account update| PA[prepare_action]
  C -->|request_human_support| HH[human_handoff]
  C -->|smalltalk / invalid args| G[generate_response]
  RK --> G
  CC --> G
  CO --> G
  CT --> G
  CK --> G
  HH --> G
  CR -->|ended: ineligible, not found, info| G
  CR -->|refund request valid| RA[request_approval]
  PA -->|ended| G
  PA -->|valid| RA
  RA -->|already pending| G
  RA -->|new request| PP[persist_pending]
  PP --> AW[await_approval: interrupt]
  AW -->|resumed after decision| EX[execute_action]
  EX --> P[persist_conversation]
  G --> P
  P --> E([END])
```

## Persistence and threads
`PostgresSaver` stores a checkpoint after every node (tables `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, created by migration 0002). **Each customer turn is its own thread** (`<conversation_id>:<message_id>`), so a pending approval never blocks the customer from chatting about something else. Conversation memory is the persisted message history plus a small `context` object (last order and ticket number, pending clarification), loaded at the start of each turn.

## Pause and resume
1. `request_approval` inserts the `approval_requests` row (unique idempotency key; unique open request per action and target).
2. `persist_pending` stores the "submitted for review" reply so the customer sees it immediately.
3. `await_approval` calls `interrupt()`. The run stops with its state checkpointed.
4. An administrator's decision is committed to the database first (row lock, must be PENDING, not expired).
5. `runner.resume` sends `Command(resume=...)`. The resume value is **ignored**: `execute_action` re-reads the decision from the database, re-validates the business rule under a row lock, performs the effect and sets `executed_at` in one transaction, then `persist_conversation` posts the outcome once (`dedupe_key = result:<approval id>`).
6. If the process dies between 4 and 5, `recover_workflows` (startup and every minute) resumes every decided-but-unfinished approval. If the checkpoint itself is gone, it finishes from the database record.

## Failure handling
Any exception in a run is logged (type and location only), a fallback message is stored with `offer_handoff`, and the customer sees it. A repeated client request (same `client_message_id`) returns the stored reply and never re-runs the graph.
