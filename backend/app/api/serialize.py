from app import schemas as s
from app.db.models import ApprovalRequest, Conversation, Customer, Ticket, TicketNote, User


def me(user: User) -> s.MeOut:
    customer = user.customer
    return s.MeOut(
        **s.UserOut.model_validate(user).model_dump(),
        phone=customer.phone if customer else None,
        company=customer.company if customer else None,
    )


def customer(c: Customer) -> s.CustomerOut:
    return s.CustomerOut(
        id=c.id,
        full_name=c.user.full_name,
        email=c.user.email,
        phone=c.phone,
        company=c.company,
        created_at=c.created_at,
    )


def ticket(t: Ticket) -> s.TicketOut:
    return s.TicketOut(
        **{
            k: getattr(t, k)
            for k in (
                "id",
                "number",
                "subject",
                "description",
                "status",
                "priority",
                "escalated",
                "customer_id",
                "assignee_id",
                "conversation_id",
                "created_at",
                "updated_at",
            )
        },
        customer_name=t.customer.user.full_name,
        assignee_name=t.assignee.full_name if t.assignee else None,
    )


def note(n: TicketNote) -> s.NoteOut:
    return s.NoteOut(
        id=n.id,
        body=n.body,
        created_at=n.created_at,
        author_name=n.author.full_name if n.author else "Former staff",
    )


def conversation(c: Conversation) -> s.ConversationOut:
    out = s.ConversationOut.model_validate(c)
    out.customer_name = c.customer.user.full_name
    return out


def approval(a: ApprovalRequest, approver_name: str | None = None) -> s.ApprovalOut:
    return s.ApprovalOut(
        **{k: getattr(a, k) for k in s.ApprovalOut.model_fields if k not in ("customer_name", "approver_name")},
        customer_name=a.customer.user.full_name,
        approver_name=approver_name,
    )
