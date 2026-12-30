"""Deterministic order rules. The LLM never decides eligibility."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Order, OrderStatus, Refund


@dataclass(frozen=True)
class Eligibility:
    eligible: bool
    reason: str


def find_for_customer(
    db: Session, tenant_id: uuid.UUID, customer_id: uuid.UUID, number: str, *, lock: bool = False
) -> Order | None:
    stmt = select(Order).where(
        Order.tenant_id == tenant_id,
        Order.customer_id == customer_id,
        func.upper(Order.number) == number.strip().upper(),
    )
    if lock:
        stmt = stmt.with_for_update()
    return db.scalar(stmt)


def history(db: Session, tenant_id: uuid.UUID, customer_id: uuid.UUID, limit: int = 10) -> list[Order]:
    stmt = (
        select(Order)
        .where(Order.tenant_id == tenant_id, Order.customer_id == customer_id)
        .order_by(Order.placed_at.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt))


def refund_eligibility(db: Session, order: Order, window_days: int, as_of: datetime | None = None) -> Eligibility:
    if order.status == OrderStatus.REFUNDED or db.scalar(select(Refund.id).where(Refund.order_id == order.id)):
        return Eligibility(False, "This order has already been refunded.")
    if order.status != OrderStatus.DELIVERED or order.delivered_at is None:
        return Eligibility(False, f"Only delivered orders can be refunded; this one is {order.status.value}.")
    if (as_of or datetime.now(UTC)) - order.delivered_at > timedelta(days=window_days):
        return Eligibility(False, f"The {window_days}-day refund window has passed.")
    return Eligibility(True, f"Delivered within the {window_days}-day refund window.")


def cancel_eligibility(order: Order) -> Eligibility:
    if order.status not in (OrderStatus.PENDING, OrderStatus.PROCESSING):
        return Eligibility(
            False, f"Only orders that have not shipped can be cancelled; this one is {order.status.value}."
        )
    return Eligibility(True, "The order has not shipped yet.")
