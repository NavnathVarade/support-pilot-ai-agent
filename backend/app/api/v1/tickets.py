import uuid
from typing import Annotated

from fastapi import APIRouter, Header
from sqlalchemy import or_, select

from app import schemas as s
from app.api import serialize
from app.api.deps import DB, CurrentUser, Paging, Staff, customer_of
from app.core.errors import Invalid
from app.db.models import Role, Ticket, TicketNote, TicketPriority, TicketStatus, User
from app.repositories.base import get_scoped, like, paginate
from app.services import audit
from app.services import tickets as service

router = APIRouter(prefix="/tickets", tags=["tickets"])


def _scoped(db: DB, user: User, ticket_id: uuid.UUID) -> Ticket:
    filters = {"customer_id": customer_of(db, user).id} if user.role == Role.CUSTOMER else {}
    return get_scoped(db, Ticket, ticket_id, user.tenant_id, **filters)


@router.post("", response_model=s.TicketOut, status_code=201)
def create_ticket(
    body: s.TicketIn,
    user: CurrentUser,
    db: DB,
    idempotency_key: Annotated[str | None, Header(max_length=100)] = None,
):
    if user.role == Role.CUSTOMER:
        customer_id = customer_of(db, user).id  # any customer_id in the body is ignored
    elif body.customer_id:
        customer_id = body.customer_id
    else:
        raise Invalid("customer_id is required for staff.")
    ticket = service.create(
        db,
        tenant_id=user.tenant_id,
        customer_id=customer_id,
        subject=body.subject,
        description=body.description,
        priority=body.priority,
        conversation_id=body.conversation_id,
        idempotency_key=f"api:{user.id}:{idempotency_key}" if idempotency_key else None,
        actor_id=user.id,
    )
    db.commit()
    return serialize.ticket(ticket)


@router.get("", response_model=s.Page[s.TicketOut])
def list_tickets(
    user: CurrentUser,
    db: DB,
    paging: Paging,
    status: TicketStatus | None = None,
    priority: TicketPriority | None = None,
    assigned: str | None = None,
    escalated: bool | None = None,
    customer_id: uuid.UUID | None = None,
):
    stmt = select(Ticket).where(Ticket.tenant_id == user.tenant_id)
    if user.role == Role.CUSTOMER:
        stmt = stmt.where(Ticket.customer_id == customer_of(db, user).id)
    else:
        if customer_id:
            stmt = stmt.where(Ticket.customer_id == customer_id)
        if assigned == "me":
            stmt = stmt.where(Ticket.assignee_id == user.id)
        elif assigned == "unassigned":
            stmt = stmt.where(Ticket.assignee_id.is_(None))
    if status:
        stmt = stmt.where(Ticket.status == status)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if escalated is not None:
        stmt = stmt.where(Ticket.escalated.is_(escalated))
    if paging.q:
        term = like(paging.q)
        stmt = stmt.where(or_(Ticket.subject.ilike(term), Ticket.number.ilike(term)))
    rows, total = paginate(
        db,
        stmt,
        paging.page,
        paging.page_size,
        paging.sort,
        {"created_at": Ticket.created_at, "updated_at": Ticket.updated_at, "number": Ticket.number},
    )
    return s.Page(items=[serialize.ticket(t) for t in rows], total=total, page=paging.page, page_size=paging.page_size)


@router.get("/{ticket_id}", response_model=s.TicketDetailOut)
def get_ticket(ticket_id: uuid.UUID, user: CurrentUser, db: DB):
    ticket = _scoped(db, user, ticket_id)
    notes = []
    if user.role != Role.CUSTOMER:
        notes = [
            serialize.note(n)
            for n in db.scalars(
                select(TicketNote).where(TicketNote.ticket_id == ticket.id).order_by(TicketNote.created_at)
            )
        ]
    return s.TicketDetailOut(**serialize.ticket(ticket).model_dump(), notes=notes)


@router.patch("/{ticket_id}", response_model=s.TicketOut)
def update_ticket(ticket_id: uuid.UUID, body: s.TicketPatch, user: CurrentUser, db: DB):
    ticket = service.update(db, user, _scoped(db, user, ticket_id), body)
    db.commit()
    return serialize.ticket(ticket)


@router.post("/{ticket_id}/notes", response_model=s.NoteOut, status_code=201)
def add_note(ticket_id: uuid.UUID, body: s.NoteIn, user: Staff, db: DB):
    ticket = _scoped(db, user, ticket_id)
    note = TicketNote(tenant_id=user.tenant_id, ticket_id=ticket.id, author_id=user.id, body=body.body)
    db.add(note)
    db.flush()
    audit.record(db, user.tenant_id, user.id, "ticket.note_added", "ticket", ticket.id)
    db.commit()
    db.refresh(note)
    return serialize.note(note)
