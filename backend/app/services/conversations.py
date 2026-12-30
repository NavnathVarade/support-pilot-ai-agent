import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import (
    Conversation,
    ConversationStatus,
    Message,
    MessageRole,
    Ticket,
    TicketPriority,
    utcnow,
)
from app.services import audit, tickets


def add_message(
    db: Session,
    conversation: Conversation,
    role: MessageRole,
    content: str,
    *,
    author_user_id: uuid.UUID | None = None,
    citations: list[Any] | None = None,
    meta: dict[str, Any] | None = None,
    dedupe_key: str | None = None,
) -> tuple[Message, bool]:
    """Returns (message, created). A repeated dedupe key returns the stored message."""
    new_id = db.scalar(
        insert(Message)
        .values(
            id=uuid.uuid4(),
            tenant_id=conversation.tenant_id,
            conversation_id=conversation.id,
            author_user_id=author_user_id,
            role=role,
            content=content,
            citations=citations or [],
            meta=meta or {},
            dedupe_key=dedupe_key,
            created_at=utcnow(),
        )
        .on_conflict_do_nothing(index_elements=["conversation_id", "dedupe_key"])
        .returning(Message.id)
    )
    if new_id is None:
        existing = db.scalar(
            select(Message).where(Message.conversation_id == conversation.id, Message.dedupe_key == dedupe_key)
        )
        assert existing is not None  # noqa: S101 - guaranteed by the unique constraint
        return existing, False
    conversation.updated_at = utcnow()
    return db.get_one(Message, new_id), True


def recent_history(db: Session, conversation_id: uuid.UUID, limit: int = 10) -> list[dict[str, str]]:
    rows = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    ).all()
    return [{"role": r.role.value, "content": r.content[:1500]} for r in reversed(rows)]


def handoff(db: Session, conversation: Conversation, reason: str, actor_id: uuid.UUID) -> Ticket:
    """Moves a conversation to humans and ensures one escalated ticket exists for this episode."""
    db.refresh(conversation, with_for_update=True)
    existing = db.scalar(
        select(Ticket)
        .where(
            Ticket.conversation_id == conversation.id,
            Ticket.escalated.is_(True),
            Ticket.status.not_in(tickets.CLOSED_STATES),
        )
        .limit(1)
    )
    conversation.status = ConversationStatus.HANDOFF
    if existing:
        return existing
    ticket = tickets.create(
        db,
        tenant_id=conversation.tenant_id,
        customer_id=conversation.customer_id,
        conversation_id=conversation.id,
        subject=f"Human support requested: {conversation.title}",
        description=reason,
        priority=TicketPriority.HIGH,
        escalated=True,
        actor_id=actor_id,
    )
    audit.record(db, conversation.tenant_id, actor_id, "conversation.handoff", "conversation", conversation.id)
    return ticket
