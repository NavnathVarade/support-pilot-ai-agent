"""The agent's tools.

Security model: argument schemas contain no customer, user or tenant identifiers. Every query is scoped
by `ToolContext`, which is built from the authenticated session.
"""

import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.base import ToolSpec
from app.db.models import Conversation, Customer, Ticket, TicketPriority
from app.observability import events, tracing
from app.services import conversations, orders, tickets
from app.services.settings import tenant_settings

log = logging.getLogger(__name__)

OrderNumber = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[Oo][Rr][Dd]-\d{3,12}$")
]
TicketNumber = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[Tt][Cc][Kk]-\d{3,12}$")
]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class Args(BaseModel):
    model_config = ConfigDict(extra="ignore")  # unknown keys (e.g. customer_id) are dropped


class NoArgs(Args):
    pass


class SearchArgs(Args):
    query: Annotated[str, StringConstraints(min_length=1, max_length=4000)]


class OrderArgs(Args):
    order_number: OrderNumber | None = None


class OrderActionArgs(OrderArgs):
    reason: Reason = ""


class TicketArgs(Args):
    subject: Short
    description: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    priority: TicketPriority = TicketPriority.MEDIUM


class TicketLookupArgs(Args):
    ticket_number: TicketNumber | None = None


class AccountArgs(Args):
    full_name: Short | None = None
    phone: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9+()\- .]{5,30}$")] | None = None
    company: Short | None = None

    @model_validator(mode="after")
    def _something(self) -> "AccountArgs":
        if not (self.full_name or self.phone or self.company):
            raise ValueError("nothing to change")
        return self


class HandoffArgs(Args):
    reason: Reason = Field("Customer asked for a human")


@dataclass
class ToolContext:
    db: Session
    tenant_id: uuid.UUID
    customer_id: uuid.UUID
    user_id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    run_id: str


def _order_dict(order: Any) -> dict[str, Any]:
    return {
        "number": order.number,
        "status": order.status.value,
        "total": f"{order.total:.2f} {order.currency}",
        "placed": order.placed_at.date().isoformat(),
        "delivered": order.delivered_at.date().isoformat() if order.delivered_at else None,
        "tracking": order.tracking_number,
        "items": [f"{i.quantity} x {i.product_name}" for i in order.items],
    }


def get_customer_details(ctx: ToolContext, args: NoArgs) -> dict[str, Any]:
    customer = ctx.db.scalar(
        select(Customer).where(Customer.id == ctx.customer_id, Customer.tenant_id == ctx.tenant_id)
    )
    assert customer is not None  # noqa: S101 - the session guarantees it
    return {
        "name": customer.user.full_name,
        "email": customer.user.email,
        "phone": customer.phone,
        "company": customer.company,
    }


def get_order_status(ctx: ToolContext, args: OrderArgs) -> dict[str, Any]:
    order = orders.find_for_customer(ctx.db, ctx.tenant_id, ctx.customer_id, args.order_number or "")
    return {"found": False} if order is None else {"found": True, **_order_dict(order)}


def get_order_history(ctx: ToolContext, args: NoArgs) -> dict[str, Any]:
    return {"orders": [_order_dict(o) for o in orders.history(ctx.db, ctx.tenant_id, ctx.customer_id, 5)]}


def create_support_ticket(ctx: ToolContext, args: TicketArgs) -> dict[str, Any]:
    ticket = tickets.create(
        ctx.db,
        tenant_id=ctx.tenant_id,
        customer_id=ctx.customer_id,
        conversation_id=ctx.conversation_id,
        subject=args.subject,
        description=args.description,
        priority=args.priority,
        actor_id=ctx.user_id,
        idempotency_key=f"agent:{ctx.message_id}",
    )
    return {"number": ticket.number, "subject": ticket.subject, "status": ticket.status.value}


def get_ticket_status(ctx: ToolContext, args: TicketLookupArgs) -> dict[str, Any]:
    stmt = select(Ticket).where(Ticket.tenant_id == ctx.tenant_id, Ticket.customer_id == ctx.customer_id)
    if args.ticket_number:
        stmt = stmt.where(func.upper(Ticket.number) == args.ticket_number)
    rows = ctx.db.scalars(stmt.order_by(Ticket.created_at.desc()).limit(5)).all()
    return {"tickets": [{"number": t.number, "subject": t.subject, "status": t.status.value} for t in rows]}


def check_refund_eligibility(ctx: ToolContext, args: OrderArgs) -> dict[str, Any]:
    order = orders.find_for_customer(ctx.db, ctx.tenant_id, ctx.customer_id, args.order_number or "")
    if order is None:
        return {"found": False}
    window = tenant_settings(ctx.db, ctx.tenant_id).refund_window_days
    result = orders.refund_eligibility(ctx.db, order, window)
    return {
        "found": True,
        "number": order.number,
        "eligible": result.eligible,
        "reason": result.reason,
        "amount": f"{order.total:.2f}",
        "currency": order.currency,
    }


def request_human_support(ctx: ToolContext, args: HandoffArgs) -> dict[str, Any]:
    conversation = ctx.db.get_one(Conversation, ctx.conversation_id)
    ticket = conversations.handoff(ctx.db, conversation, args.reason or "Customer asked for a human", ctx.user_id)
    return {"number": ticket.number}


HANDLERS: dict[str, Callable[[ToolContext, Any], dict[str, Any]]] = {
    f.__name__: f
    for f in (
        get_customer_details,
        get_order_status,
        get_order_history,
        create_support_ticket,
        get_ticket_status,
        check_refund_eligibility,
        request_human_support,
    )
}

# What the model may choose from: tool name -> (argument schema, description).
CATALOG: dict[str, tuple[type[Args], str]] = {
    "search_knowledge_base": (SearchArgs, "Answer a policy, product or how-to question from documents."),
    "get_customer_details": (NoArgs, "Show the signed-in customer's own account details."),
    "get_order_status": (OrderArgs, "Status of one of the customer's orders."),
    "get_order_history": (NoArgs, "List the customer's recent orders."),
    "create_support_ticket": (TicketArgs, "Open a support ticket the customer asked for."),
    "get_ticket_status": (TicketLookupArgs, "Status of the customer's tickets."),
    "check_refund_eligibility": (OrderArgs, "Say whether an order qualifies for a refund. No changes."),
    "request_refund": (OrderActionArgs, "The customer explicitly asks to refund an order."),
    "request_order_cancellation": (OrderActionArgs, "The customer explicitly asks to cancel an order."),
    "request_account_update": (AccountArgs, "The customer asks to change their name, phone or company."),
    "request_human_support": (HandoffArgs, "The customer wants a person, or is upset or stuck."),
    "respond_smalltalk": (NoArgs, "Greetings and thanks only."),
}


def specs() -> list[ToolSpec]:
    return [ToolSpec(name, description, model.model_json_schema()) for name, (model, description) in CATALOG.items()]


def validate(name: str, arguments: dict[str, Any]) -> dict[str, Any] | None:
    """Returns cleaned arguments, or None if they are unusable."""
    model = CATALOG[name][0]
    try:
        return model.model_validate(arguments).model_dump(mode="json", exclude_none=True)
    except ValidationError:
        return None


def execute(ctx: ToolContext, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Validates, runs, commits and records one tool call. Argument values are not logged."""
    start = time.perf_counter()
    status = "error"
    try:
        with tracing.span(f"tool.{name}", run_id=ctx.run_id):
            args = CATALOG[name][0].model_validate(arguments)
            result = HANDLERS[name](ctx, args)
            ctx.db.commit()
        status = "denied" if result.get("found") is False else "ok"
        return result
    finally:
        events.record(
            ctx.tenant_id,
            ctx.conversation_id,
            ctx.run_id,
            "tool",
            name,
            status,
            int((time.perf_counter() - start) * 1000),
        )
