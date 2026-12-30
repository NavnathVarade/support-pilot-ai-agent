import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import Forbidden, Invalid
from app.db.models import (
    Conversation,
    Customer,
    Role,
    Ticket,
    TicketPriority,
    TicketStatus,
    User,
    ticket_number_seq,
)
from app.repositories.base import get_scoped
from app.schemas import TicketPatch
from app.services import audit

CLOSED_STATES = (TicketStatus.RESOLVED, TicketStatus.CLOSED)


def create(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    customer_id: uuid.UUID,
    subject: str,
    description: str,
    actor_id: uuid.UUID | None,
    priority: TicketPriority = TicketPriority.MEDIUM,
    conversation_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
    escalated: bool = False,
) -> Ticket:
    """Creates a ticket. Repeating the same idempotency key returns the original ticket."""
    get_scoped(db, Customer, customer_id, tenant_id)
    if conversation_id:
        get_scoped(db, Conversation, conversation_id, tenant_id, customer_id=customer_id)
    number = f"TCK-{db.scalar(ticket_number_seq.next_value())}"
    new_id = db.scalar(
        insert(Ticket)
        .values(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            customer_id=customer_id,
            conversation_id=conversation_id,
            number=number,
            subject=subject[:200],
            description=description,
            priority=priority,
            status=TicketStatus.OPEN,
            escalated=escalated,
            idempotency_key=idempotency_key,
        )
        .on_conflict_do_nothing(index_elements=["tenant_id", "idempotency_key"])
        .returning(Ticket.id)
    )
    if new_id is None:
        existing = db.scalar(
            select(Ticket).where(Ticket.tenant_id == tenant_id, Ticket.idempotency_key == idempotency_key)
        )
        if existing is None or existing.customer_id != customer_id:
            raise Invalid("Idempotency key already used.")
        return existing
    audit.record(db, tenant_id, actor_id, "ticket.created", "ticket", new_id, {"number": number})
    return db.get_one(Ticket, new_id)


def update(db: Session, actor: User, ticket: Ticket, patch: TicketPatch) -> Ticket:
    changes = patch.model_dump(exclude_unset=True)
    if actor.role == Role.CUSTOMER and changes != {"status": TicketStatus.CLOSED}:
        raise Forbidden("Customers can only close their own tickets.")
    for field in ("status", "priority", "escalated"):
        if field in changes and changes[field] is None:
            raise Invalid(f"{field} cannot be null.")
    if changes.get("assignee_id"):
        assignee = get_scoped(db, User, changes["assignee_id"], actor.tenant_id)
        if assignee.role == Role.CUSTOMER or not assignee.is_active:
            raise Invalid("Tickets can only be assigned to active support staff.")
    new_status = changes.get("status")
    if ticket.status == TicketStatus.CLOSED and new_status not in (None, TicketStatus.CLOSED, TicketStatus.OPEN):
        raise Invalid("A closed ticket must be reopened first.")
    if new_status:
        ticket.resolved_at = (ticket.resolved_at or datetime.now(UTC)) if new_status in CLOSED_STATES else None
    for field, value in changes.items():
        setattr(ticket, field, value)
    audit.record(
        db,
        actor.tenant_id,
        actor.id,
        "ticket.updated",
        "ticket",
        ticket.id,
        patch.model_dump(mode="json", exclude_unset=True),
    )
    db.flush()
    db.refresh(ticket)
    return ticket
