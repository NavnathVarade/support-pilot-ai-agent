"""Starts, streams and resumes graph runs."""

import contextvars
import logging
import queue
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any

from langgraph.types import Command
from sqlalchemy import select

from app import schemas
from app.agent.graph import get_graph
from app.db.models import ApprovalRequest, ApprovalStatus, Conversation, Message, MessageRole
from app.db.session import session_factory
from app.observability import events, tracing
from app.services import approvals, conversations

log = logging.getLogger(__name__)
FAILURE_REPLY = (
    "Sorry, I couldn't complete that just now. Please try again, or ask for a support agent and someone will help."
)


def _config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": 15}


def _stored_reply(conversation_id: uuid.UUID, message_id: uuid.UUID) -> Message | None:
    with session_factory()() as db:
        return db.scalar(
            select(Message).where(
                Message.conversation_id == conversation_id, Message.dedupe_key == f"reply:{message_id}"
            )
        )


def _initial_state(conversation_id: uuid.UUID, message_id: uuid.UUID, user_id: uuid.UUID) -> dict[str, Any]:
    with session_factory()() as db:
        conversation = db.get_one(Conversation, conversation_id)
        message = db.get_one(Message, message_id)
        history = conversations.recent_history(db, conversation_id, 11)[:-1]
        return {
            "tenant_id": str(conversation.tenant_id),
            "customer_id": str(conversation.customer_id),
            "user_id": str(user_id),
            "conversation_id": str(conversation_id),
            "message_id": str(message_id),
            "run_id": f"{conversation_id}:{message_id}",
            "message": message.content,
            "history": history,
            "context": dict(conversation.context),
        }


def _execute(conversation_id: uuid.UUID, message_id: uuid.UUID, user_id: uuid.UUID, out: "queue.Queue[Any]") -> None:
    start = time.perf_counter()
    state: dict[str, Any] = {}
    status, final = "ok", {}
    try:
        state = _initial_state(conversation_id, message_id, user_id)
        with tracing.span("agent.run", run_id=state["run_id"]):
            graph = get_graph()
            config = _config(state["run_id"])
            for mode, chunk in graph.stream(state, config, stream_mode=["custom", "values"]):
                if mode == "custom":
                    out.put((chunk["event"], chunk["data"]))
                else:
                    final = chunk
    except Exception:
        status = "error"
        log.exception("agent run failed")
        try:
            with session_factory()() as db:
                conversation = db.get_one(Conversation, conversation_id)
                conversations.add_message(
                    db,
                    conversation,
                    MessageRole.ASSISTANT,
                    FAILURE_REPLY,
                    meta={"fallback": True, "offer_handoff": True, "error": True},
                    dedupe_key=f"reply:{message_id}",
                )
                db.commit()
        except Exception:
            log.exception("could not store fallback reply")
    finally:
        reply = _stored_reply(conversation_id, message_id)
        if reply:
            out.put(("message", schemas.MessageOut.model_validate(reply).model_dump(mode="json")))
        else:
            out.put(("error", {"message": FAILURE_REPLY}))
        if state:
            meta = final.get("meta", {})
            if status == "ok" and meta.get("fallback"):
                status = "fallback"
            events.record(
                uuid.UUID(state["tenant_id"]),
                conversation_id,
                state["run_id"],
                "run",
                final.get("tool", "unknown"),
                status,
                int((time.perf_counter() - start) * 1000),
                {
                    "input_tokens": final.get("input_tokens", 0),
                    "output_tokens": final.get("output_tokens", 0),
                    "citations": len(final.get("citations", [])),
                },
            )
        out.put(None)


def run_turn(conversation_id: uuid.UUID, message_id: uuid.UUID, user_id: uuid.UUID) -> Iterator[tuple[str, dict]]:
    """Runs in its own thread so a disconnecting client cannot abort a half-finished workflow."""
    out: queue.Queue[Any] = queue.Queue()
    context = contextvars.copy_context()
    threading.Thread(
        target=context.run, args=(_execute, conversation_id, message_id, user_id, out), daemon=False
    ).start()
    while (item := out.get(timeout=180)) is not None:
        yield item


def resume(approval_id: uuid.UUID) -> bool:
    """Continues a decided workflow. Safe to call repeatedly. Returns True once completed."""
    with session_factory()() as db:
        approval = db.get_one(ApprovalRequest, approval_id)
        if approval.completed_at:
            return True
        if approval.status == ApprovalStatus.PENDING:
            return False
        thread_id = approval.thread_id
    try:
        graph = get_graph()
        config = _config(thread_id)
        if graph.get_state(config).next:
            graph.invoke(Command(resume={"approval_id": str(approval_id)}), config)
        with session_factory()() as db:
            if not db.get_one(ApprovalRequest, approval_id).completed_at:
                # Checkpoint missing or already past the pause: finish from the database record.
                approvals.execute(db, approval_id)
                approvals.post_outcome(db, approval_id)
        return True
    except Exception:
        log.exception("could not resume approval", extra={"data": {"approval_id": str(approval_id)}})
        return False


def recover_workflows() -> int:
    """Expires overdue requests and finishes decided ones interrupted by a crash or restart."""
    with session_factory()() as db:
        approvals.expire_overdue(db)
        pending = db.scalars(
            select(ApprovalRequest.id).where(
                ApprovalRequest.status != ApprovalStatus.PENDING, ApprovalRequest.completed_at.is_(None)
            )
        ).all()
    return sum(resume(approval_id) for approval_id in pending)
