import json
import uuid
from collections.abc import Iterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app import schemas as s
from app.agent import runner
from app.api import serialize
from app.api.deps import DB, CurrentUser, Paging, Staff, customer_of
from app.core import ratelimit
from app.core.errors import Conflict, Forbidden
from app.db.models import Conversation, ConversationStatus, Message, MessageRole, Role, User
from app.repositories.base import get_scoped, like, paginate
from app.services import audit
from app.services import conversations as service

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _scoped(db: DB, user: User, conversation_id: uuid.UUID) -> Conversation:
    filters = {"customer_id": customer_of(db, user).id} if user.role == Role.CUSTOMER else {}
    return get_scoped(db, Conversation, conversation_id, user.tenant_id, **filters)


@router.post("", response_model=s.ConversationOut, status_code=201)
def create(body: s.ConversationIn, user: CurrentUser, db: DB):
    customer = customer_of(db, user)
    conversation = Conversation(
        tenant_id=user.tenant_id, customer_id=customer.id, title=body.title or "New conversation"
    )
    db.add(conversation)
    db.commit()
    return serialize.conversation(conversation)


@router.get("", response_model=s.Page[s.ConversationOut])
def list_conversations(
    user: CurrentUser,
    db: DB,
    paging: Paging,
    status: ConversationStatus | None = None,
    customer_id: uuid.UUID | None = None,
):
    stmt = select(Conversation).where(Conversation.tenant_id == user.tenant_id)
    if user.role == Role.CUSTOMER:
        stmt = stmt.where(Conversation.customer_id == customer_of(db, user).id)
    elif customer_id:
        stmt = stmt.where(Conversation.customer_id == customer_id)
    if status:
        stmt = stmt.where(Conversation.status == status)
    if paging.q:
        stmt = stmt.where(Conversation.title.ilike(like(paging.q)))
    sort = "-updated_at" if paging.sort == "-created_at" else paging.sort
    rows, total = paginate(
        db,
        stmt,
        paging.page,
        paging.page_size,
        sort,
        {"updated_at": Conversation.updated_at, "title": Conversation.title},
    )
    return s.Page(
        items=[serialize.conversation(c) for c in rows],
        total=total,
        page=paging.page,
        page_size=paging.page_size,
    )


@router.get("/{conversation_id}", response_model=s.ConversationOut)
def get(conversation_id: uuid.UUID, user: CurrentUser, db: DB):
    return serialize.conversation(_scoped(db, user, conversation_id))


@router.patch("/{conversation_id}", response_model=s.ConversationOut)
def set_status(conversation_id: uuid.UUID, body: s.ConversationStatusIn, user: Staff, db: DB):
    """Staff end a handoff (back to the assistant) or close the conversation."""
    conversation = _scoped(db, user, conversation_id)
    conversation.status = ConversationStatus(body.status)
    audit.record(
        db,
        user.tenant_id,
        user.id,
        "conversation.status",
        "conversation",
        conversation.id,
        {"status": body.status},
    )
    db.commit()
    return serialize.conversation(conversation)


@router.get("/{conversation_id}/messages", response_model=list[s.MessageOut])
def messages(conversation_id: uuid.UUID, user: CurrentUser, db: DB):
    conversation = _scoped(db, user, conversation_id)
    rows = db.scalars(
        select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at.desc()).limit(500)
    ).all()
    return list(reversed(rows))


@router.post("/{conversation_id}/handoff", response_model=s.ConversationOut)
def handoff(conversation_id: uuid.UUID, body: s.HandoffIn, user: CurrentUser, db: DB):
    conversation = _scoped(db, user, conversation_id)
    if conversation.status == ConversationStatus.CLOSED:
        raise Conflict("This conversation is closed.")
    ticket = service.handoff(db, conversation, body.reason, user.id)
    service.add_message(
        db,
        conversation,
        MessageRole.ASSISTANT,
        f"I've asked our support team to join. Your reference is {ticket.number}.",
        meta={"intent": "human_handoff"},
        dedupe_key=f"handoff:{ticket.id}",
    )
    db.commit()
    return serialize.conversation(conversation)


@router.post("/{conversation_id}/messages", response_model=s.SendResult)
def send(conversation_id: uuid.UUID, body: s.MessageIn, request: Request, user: CurrentUser, db: DB):
    """Customers talk to the agent (or to staff during a handoff). Staff reply as humans.

    Send `Accept: text/event-stream` to receive `status`, `token`, `message` and `error` events.
    """
    conversation = _scoped(db, user, conversation_id)
    if conversation.status == ConversationStatus.CLOSED:
        raise Conflict("This conversation is closed.")
    ratelimit.hit(db, "message", str(user.id), 30)
    dedupe = f"client:{body.client_message_id}" if body.client_message_id else None

    if user.role == Role.CUSTOMER:
        role = MessageRole.CUSTOMER
    elif conversation.status == ConversationStatus.HANDOFF:
        role = MessageRole.AGENT
    else:
        raise Forbidden("Staff can only reply while a conversation is handed off.")

    if conversation.title == "New conversation" and role == MessageRole.CUSTOMER:
        conversation.title = body.content[:80]
    message, created = service.add_message(
        db,
        conversation,
        role,
        body.content,
        author_user_id=user.id,
        dedupe_key=dedupe,
        meta={"author": user.full_name} if role == MessageRole.AGENT else None,
    )
    db.commit()
    user_message = s.MessageOut.model_validate(message)
    wants_stream = "text/event-stream" in request.headers.get("accept", "")
    run_agent = role == MessageRole.CUSTOMER and conversation.status == ConversationStatus.ACTIVE

    if not created:
        # A retried request must not run the agent (or its side effects) again.
        reply = db.scalar(
            select(Message).where(
                Message.conversation_id == conversation.id, Message.dedupe_key == f"reply:{message.id}"
            )
        )
        events: Iterator[tuple[str, dict]] = iter(
            [("message", s.MessageOut.model_validate(reply).model_dump(mode="json"))] if reply else []
        )
    elif run_agent:
        events = runner.run_turn(conversation.id, message.id, user.id)
    else:
        events = iter([])

    if wants_stream:

        def stream() -> Iterator[str]:
            yield f"event: accepted\ndata: {user_message.model_dump_json()}\n\n"
            for name, data in events:
                yield f"event: {name}\ndata: {json.dumps(data)}\n\n"
            yield "event: done\ndata: {}\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    reply_out = None
    for name, data in events:
        if name == "message":
            reply_out = s.MessageOut.model_validate(data)
    return s.SendResult(user_message=user_message, reply=reply_out)
