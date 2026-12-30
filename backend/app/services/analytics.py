"""Aggregations over real rows. Nothing here is estimated or hard-coded."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Date, Float, cast, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AgentEvent,
    ApprovalRequest,
    ApprovalStatus,
    Conversation,
    ConversationStatus,
    Customer,
    Document,
    DocumentStatus,
    Message,
    Ticket,
    TicketStatus,
)


def _count(db: Session, model: Any, *where: Any) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _grouped(db: Session, column: Any, *where: Any) -> dict[str, int]:
    rows = db.execute(select(column, func.count()).where(*where).group_by(column)).all()
    return {getattr(k, "value", k): v for k, v in rows}


def overview(db: Session, tenant_id: uuid.UUID, days: int) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    t = tenant_id
    return {
        "days": days,
        "customers": _count(db, Customer, Customer.tenant_id == t),
        "open_tickets": _count(
            db, Ticket, Ticket.tenant_id == t, Ticket.status.not_in([TicketStatus.RESOLVED, TicketStatus.CLOSED])
        ),
        "conversations": _count(db, Conversation, Conversation.tenant_id == t, Conversation.created_at >= since),
        "handoffs": _count(
            db, Conversation, Conversation.tenant_id == t, Conversation.status == ConversationStatus.HANDOFF
        ),
        "messages": _count(db, Message, Message.tenant_id == t, Message.created_at >= since),
        "pending_approvals": _count(
            db, ApprovalRequest, ApprovalRequest.tenant_id == t, ApprovalRequest.status == ApprovalStatus.PENDING
        ),
        "documents_ready": _count(db, Document, Document.tenant_id == t, Document.status == DocumentStatus.READY),
        "documents_failed": _count(db, Document, Document.tenant_id == t, Document.status == DocumentStatus.FAILED),
    }


def tickets(db: Session, tenant_id: uuid.UUID, days: int) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    scope = Ticket.tenant_id == tenant_id
    day = cast(func.timezone("UTC", Ticket.created_at), Date)
    daily = dict(db.execute(select(day, func.count()).where(scope, Ticket.created_at >= since).group_by(day)).all())
    today = datetime.now(UTC).date()
    hours = db.scalar(
        select(func.avg(func.extract("epoch", Ticket.resolved_at - Ticket.created_at) / 3600)).where(
            scope, Ticket.resolved_at.is_not(None), Ticket.created_at >= since
        )
    )
    return {
        "by_status": _grouped(db, Ticket.status, scope),
        "by_priority": _grouped(db, Ticket.priority, scope),
        "created_per_day": [
            {"date": d.isoformat(), "count": daily.get(d, 0)}
            for d in (today - timedelta(days=i) for i in range(days - 1, -1, -1))
        ],
        "avg_resolution_hours": round(float(hours), 1) if hours is not None else None,
    }


def agent(db: Session, tenant_id: uuid.UUID, days: int) -> dict[str, Any]:
    since = datetime.now(UTC) - timedelta(days=days)
    scope = (AgentEvent.tenant_id == tenant_id, AgentEvent.created_at >= since)
    runs = (*scope, AgentEvent.kind == "run")
    total, avg, p95, tokens_in, tokens_out = db.execute(
        select(
            func.count(),
            func.avg(AgentEvent.latency_ms),
            func.percentile_cont(0.95).within_group(AgentEvent.latency_ms),
            func.sum(cast(AgentEvent.data["input_tokens"].astext, Float)),
            func.sum(cast(AgentEvent.data["output_tokens"].astext, Float)),
        ).where(*runs)
    ).one()
    tool_rows = db.execute(
        select(AgentEvent.name, AgentEvent.status, func.count())
        .where(*scope, AgentEvent.kind == "tool")
        .group_by(AgentEvent.name, AgentEvent.status)
    ).all()
    tools: dict[str, dict[str, int]] = {}
    for name, status, count in tool_rows:
        tools.setdefault(name, {"ok": 0, "denied": 0, "error": 0})[status] = count
    return {
        "runs": total,
        "avg_latency_ms": round(float(avg)) if avg is not None else None,
        "p95_latency_ms": round(float(p95)) if p95 is not None else None,
        "input_tokens": int(tokens_in or 0),
        "output_tokens": int(tokens_out or 0),
        "by_intent": _grouped(db, AgentEvent.name, *runs),
        "by_status": _grouped(db, AgentEvent.status, *runs),
        "tools": [{"name": n, **v} for n, v in sorted(tools.items())],
    }
