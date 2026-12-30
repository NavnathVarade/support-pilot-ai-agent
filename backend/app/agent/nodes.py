"""Graph nodes. Each opens its own short transaction."""

import logging
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from langgraph.config import get_stream_writer
from langgraph.types import interrupt
from sqlalchemy.orm import Session

from app.agent import tools
from app.agent.state import AgentState
from app.ai.base import INSUFFICIENT, Source, Usage
from app.ai.factory import get_chat
from app.db.models import (
    ActionType,
    ApprovalRequest,
    ApprovalStatus,
    Conversation,
    MessageRole,
)
from app.db.session import session_factory
from app.observability import events
from app.rag import citations, retrieval
from app.services import approvals, conversations, orders

log = logging.getLogger(__name__)

NO_ANSWER = (
    "I don't have enough information in our knowledge base to answer that reliably. "
    "Would you like me to connect you with a support agent?"
)
ACTIVITY = {
    "classify_intent": "Understanding your request",
    "retrieve_knowledge": "Searching the knowledge base",
    "check_customer": "Looking up your account",
    "check_order": "Checking your orders",
    "create_ticket": "Creating a ticket",
    "check_ticket": "Checking your tickets",
    "check_refund_eligibility": "Checking refund eligibility",
    "prepare_action": "Validating your request",
    "request_approval": "Submitting for approval",
    "human_handoff": "Contacting the support team",
    "generate_response": "Writing a reply",
}


def _emit(event: str, data: dict[str, Any]) -> None:
    get_stream_writer()({"event": event, "data": data})


def _status(node: str) -> None:
    _emit("status", {"step": node, "label": ACTIVITY[node]})


@contextmanager
def _tool_context(state: AgentState) -> Iterator[tools.ToolContext]:
    with session_factory()() as db:
        yield tools.ToolContext(
            db=db,
            tenant_id=uuid.UUID(state["tenant_id"]),
            customer_id=uuid.UUID(state["customer_id"]),
            user_id=uuid.UUID(state["user_id"]),
            conversation_id=uuid.UUID(state["conversation_id"]),
            message_id=uuid.UUID(state["message_id"]),
            run_id=state["run_id"],
        )


def _remember(db: Session, state: AgentState, **values: Any) -> None:
    conversation = db.get_one(Conversation, uuid.UUID(state["conversation_id"]))
    conversation.context = {**conversation.context, **values}
    db.commit()


def _need_order(state: AgentState) -> dict[str, Any]:
    with session_factory()() as db:
        _remember(db, state, pending_tool=state["tool"])
    return {"reply": "Which order is this about? Please send the order number, for example ORD-1001."}


def _not_found(number: str) -> str:
    return f"I couldn't find order {number} on your account. Please check the number."


def classify_intent(state: AgentState) -> dict[str, Any]:
    _status("classify_intent")
    usage = Usage()
    # The current message is already stored; the model receives it separately from history.
    history = state["history"]
    call = get_chat().select_tool(state["message"], history, tools.specs(), state["context"], usage)
    name, arguments = call.name, call.arguments
    if name not in tools.CATALOG:
        log.warning("model chose an unknown tool")
        name, arguments = "search_knowledge_base", {"query": state["message"]}
    if name == "search_knowledge_base":
        arguments = {"query": state["message"]}
    cleaned = tools.validate(name, arguments)
    update: dict[str, Any] = {
        "tool": name,
        "arguments": cleaned or {},
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "meta": {"intent": name},
    }
    if cleaned is None:
        update["tool"] = "invalid_arguments"
        update["reply"] = (
            "I couldn't read the details of that request. Please include the exact order number "
            "(like ORD-1001) or the new value you want."
        )
    with session_factory()() as db:
        _remember(db, state, pending_tool=None)
    return update


def retrieve_knowledge(state: AgentState) -> dict[str, Any]:
    _status("retrieve_knowledge")
    start = time.perf_counter()
    query = state["message"]
    # Short follow-ups ("and for sale items?") need the previous question to retrieve well.
    if len(query.split()) <= 5:
        previous = [h["content"] for h in state["history"] if h["role"] == "CUSTOMER"]
        if previous:
            query = f"{previous[-1]} {query}"
    with session_factory()() as db:
        results = retrieval.retrieve(db, uuid.UUID(state["tenant_id"]), query)
        db.commit()
    events.record(
        uuid.UUID(state["tenant_id"]),
        uuid.UUID(state["conversation_id"]),
        state["run_id"],
        "retrieval",
        "search_knowledge_base",
        "ok" if results else "fallback",
        int((time.perf_counter() - start) * 1000),
        {"hits": len(results), "top_score": max((r.score for r in results), default=0)},
    )
    return {
        "sources": [{**r.__dict__, "chunk_id": str(r.chunk_id), "document_id": str(r.document_id)} for r in results]
    }


def check_customer(state: AgentState) -> dict[str, Any]:
    _status("check_customer")
    with _tool_context(state) as ctx:
        data = tools.execute(ctx, "get_customer_details", {})
    lines = [f"Name: {data['name']}", f"Email: {data['email']}"]
    lines += [f"Phone: {data['phone'] or 'not set'}", f"Company: {data['company'] or 'not set'}"]
    return {"reply": "Here are your account details.\n" + "\n".join(lines)}


def _order_line(o: dict[str, Any]) -> str:
    return f"{o['number']}: {o['status']}, {o['total']}, placed {o['placed']} ({', '.join(o['items'])})"


def check_order(state: AgentState) -> dict[str, Any]:
    _status("check_order")
    args = state["arguments"]
    with _tool_context(state) as ctx:
        if state["tool"] == "get_order_status":
            if not args.get("order_number"):
                return _need_order(state)
            data = tools.execute(ctx, "get_order_status", args)
            if not data["found"]:
                return {"reply": _not_found(args["order_number"])}
            _remember(ctx.db, state, last_order_number=data["number"])
            reply = f"Order {data['number']} is {data['status']}.\nTotal: {data['total']}, placed {data['placed']}."
            if data["delivered"]:
                reply += f"\nDelivered {data['delivered']}."
            if data["tracking"]:
                reply += f"\nTracking number: {data['tracking']}."
            return {"reply": reply + f"\nItems: {', '.join(data['items'])}."}
        data = tools.execute(ctx, "get_order_history", {})
    if not data["orders"]:
        return {"reply": "You don't have any orders yet."}
    return {"reply": "Your recent orders:\n" + "\n".join(_order_line(o) for o in data["orders"])}


def create_ticket(state: AgentState) -> dict[str, Any]:
    # Not retried automatically; the tool is also idempotent per customer message.
    _status("create_ticket")
    with _tool_context(state) as ctx:
        data = tools.execute(ctx, "create_support_ticket", state["arguments"])
        _remember(ctx.db, state, last_ticket_number=data["number"])
    return {"reply": f'I created ticket {data["number"]}: "{data["subject"]}". Our support team will follow up there.'}


def check_ticket(state: AgentState) -> dict[str, Any]:
    _status("check_ticket")
    with _tool_context(state) as ctx:
        data = tools.execute(ctx, "get_ticket_status", state["arguments"])
    if not data["tickets"]:
        number = state["arguments"].get("ticket_number")
        return {"reply": f"I couldn't find ticket {number} on your account." if number else "You have no tickets."}
    lines = [f"{t['number']} ({t['status']}): {t['subject']}" for t in data["tickets"]]
    return {"reply": "\n".join(lines)}


def check_refund_eligibility(state: AgentState) -> dict[str, Any]:
    _status("check_refund_eligibility")
    number = state["arguments"].get("order_number")
    if not number:
        return _need_order(state)
    with _tool_context(state) as ctx:
        data = tools.execute(ctx, "check_refund_eligibility", {"order_number": number})
        if data["found"]:
            _remember(ctx.db, state, last_order_number=data["number"])
    if not data["found"]:
        return {"reply": _not_found(number)}
    if not data["eligible"]:
        return {"reply": f"Order {data['number']} is not eligible for a refund. {data['reason']}"}
    if state["tool"] == "check_refund_eligibility":
        return {
            "reply": f"Order {data['number']} is eligible for a refund of {data['amount']} {data['currency']}. "
            f'{data["reason"]} Say "refund {data["number"]}" if you want me to submit it for approval.'
        }
    payload = {
        "order_number": data["number"],
        "amount": data["amount"],
        "currency": data["currency"],
        "reason": state["arguments"].get("reason", ""),
        "eligibility": data["reason"],
    }
    return {"meta": {**state["meta"], "action": ActionType.REFUND.value, "target": data["number"], "payload": payload}}


def prepare_action(state: AgentState) -> dict[str, Any]:
    """Backend validation for cancellation and account changes before asking a human."""
    _status("prepare_action")
    args = state["arguments"]
    if state["tool"] == "request_account_update":
        changes = {k: v for k, v in args.items() if k in approvals.ACCOUNT_FIELDS}
        return {
            "meta": {
                **state["meta"],
                "action": ActionType.UPDATE_ACCOUNT.value,
                "target": state["customer_id"],
                "payload": {"changes": changes},
            }
        }
    number = args.get("order_number")
    if not number:
        return _need_order(state)
    with session_factory()() as db:
        order = orders.find_for_customer(db, uuid.UUID(state["tenant_id"]), uuid.UUID(state["customer_id"]), number)
        if order is None:
            return {"reply": _not_found(number)}
        _remember(db, state, last_order_number=order.number)
        check = orders.cancel_eligibility(order)
        if not check.eligible:
            return {"reply": f"Order {order.number} can't be cancelled. {check.reason}"}
        payload = {
            "order_number": order.number,
            "amount": f"{order.total:.2f}",
            "currency": order.currency,
            "reason": args.get("reason", ""),
        }
    return {
        "meta": {
            **state["meta"],
            "action": ActionType.CANCEL_ORDER.value,
            "target": payload["order_number"],
            "payload": payload,
        }
    }


def request_approval(state: AgentState) -> dict[str, Any]:
    _status("request_approval")
    meta = state["meta"]
    action = ActionType(meta["action"])
    with session_factory()() as db:
        approval, ours = approvals.open_request(
            db,
            tenant_id=uuid.UUID(state["tenant_id"]),
            customer_id=uuid.UUID(state["customer_id"]),
            conversation_id=uuid.UUID(state["conversation_id"]),
            actor_id=uuid.UUID(state["user_id"]),
            action=action,
            target=meta["target"],
            payload=meta["payload"],
            idempotency_key=f"{state['message_id']}:{action.value}",
            thread_id=state["run_id"],
        )
        db.commit()
    label = approvals.LABELS[action]
    if not ours:
        return {"reply": f"A {label} request ({approval.number}) is already waiting for review."}
    return {
        "approval_id": str(approval.id),
        "reply": f"I've submitted your {label} request ({approval.number}) for review by our team. "
        "Nothing changes until they approve it; I'll post the result here.",
        "meta": {"intent": state["tool"], "approval_number": approval.number, "pending_approval": True},
    }


def await_approval(state: AgentState) -> dict[str, Any]:
    with session_factory()() as db:
        status = db.get_one(ApprovalRequest, uuid.UUID(state["approval_id"])).status
    if status == ApprovalStatus.PENDING:
        interrupt({"approval_id": state["approval_id"]})
    return {}


def execute_action(state: AgentState) -> dict[str, Any]:
    with session_factory()() as db:
        outcome = approvals.execute(db, uuid.UUID(state["approval_id"]))
    return {"reply": outcome}


def human_handoff(state: AgentState) -> dict[str, Any]:
    _status("human_handoff")
    with _tool_context(state) as ctx:
        data = tools.execute(ctx, "request_human_support", state["arguments"])
    return {
        "reply": f"I've asked our support team to join this conversation. Your reference is {data['number']}. "
        "You can keep typing; a person will reply here."
    }


def generate_response(state: AgentState) -> dict[str, Any]:
    _status("generate_response")
    if state.get("reply"):
        _emit("token", {"text": state["reply"]})
        return {}
    if state["tool"] == "respond_smalltalk":
        reply = "Hello! I can answer policy questions, check orders and tickets, or connect you with a person."
        _emit("token", {"text": reply})
        return {"reply": reply}

    sources = [
        retrieval.Retrieved(
            uuid.UUID(s["chunk_id"]), uuid.UUID(s["document_id"]), s["title"], s["page"], s["content"], s["score"]
        )
        for s in state.get("sources", [])
    ]
    usage = Usage()
    text, held, streaming = "", "", False
    if sources:
        numbered = [Source(i, s.title, s.content) for i, s in enumerate(sources, 1)]
        for piece in get_chat().stream_answer(state["message"], numbered, state["history"], usage):
            text += piece
            if streaming:
                _emit("token", {"text": piece})
                continue
            held += piece
            # Hold the first characters back so the sentinel is never shown to the customer.
            if len(held) > len(INSUFFICIENT) and not held.lstrip().startswith(INSUFFICIENT):
                _emit("token", {"text": held})
                streaming = True
    answer, cited = citations.finalize(text, sources)
    grounded = bool(cited) and INSUFFICIENT not in text
    return {
        # The final `message` event replaces streamed text, so an ungrounded draft is discarded.
        "reply": answer if grounded else NO_ANSWER,
        "citations": cited if grounded else [],
        "meta": {**state["meta"], **({} if grounded else {"fallback": True, "offer_handoff": True})},
        "input_tokens": state.get("input_tokens", 0) + usage.input_tokens,
        "output_tokens": state.get("output_tokens", 0) + usage.output_tokens,
    }


def _public_meta(meta: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in meta.items() if k not in ("payload", "target", "action")}


def _save_reply(state: AgentState) -> None:
    with session_factory()() as db:
        conversation = db.get_one(Conversation, uuid.UUID(state["conversation_id"]))
        conversations.add_message(
            db,
            conversation,
            MessageRole.ASSISTANT,
            state["reply"],
            citations=state.get("citations", []),
            meta=_public_meta(state.get("meta", {})),
            dedupe_key=f"reply:{state['message_id']}",
        )
        db.commit()


def persist_pending(state: AgentState) -> dict[str, Any]:
    _save_reply(state)
    return {}


def persist_conversation(state: AgentState) -> dict[str, Any]:
    if state.get("approval_id"):
        with session_factory()() as db:
            approvals.post_outcome(db, uuid.UUID(state["approval_id"]))
    else:
        _save_reply(state)
    return {}
