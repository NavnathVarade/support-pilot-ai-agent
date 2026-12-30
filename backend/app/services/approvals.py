"""Approval decisions and exactly-once execution of sensitive actions."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.db.models import (
    ActionType,
    ApprovalRequest,
    ApprovalStatus,
    Conversation,
    Customer,
    MessageRole,
    OrderStatus,
    Refund,
    User,
    approval_number_seq,
)
from app.repositories.base import get_scoped
from app.services import audit, conversations, orders
from app.services.settings import tenant_settings

log = logging.getLogger(__name__)
ACCOUNT_FIELDS = ("full_name", "phone", "company")
LABELS = {
    ActionType.REFUND: "refund",
    ActionType.CANCEL_ORDER: "cancellation",
    ActionType.UPDATE_ACCOUNT: "account change",
}


def open_request(
    db: Session,
    *,
    tenant_id: uuid.UUID,
    customer_id: uuid.UUID,
    conversation_id: uuid.UUID,
    actor_id: uuid.UUID,
    action: ActionType,
    target: str,
    payload: dict,
    idempotency_key: str,
    thread_id: str,
) -> tuple[ApprovalRequest, bool]:
    """Returns (request, is_ours). is_ours is False when another request is already pending."""
    number = f"APR-{db.scalar(approval_number_seq.next_value())}"
    hours = tenant_settings(db, tenant_id).approval_expiry_hours
    new_id = db.scalar(
        insert(ApprovalRequest)
        .values(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            customer_id=customer_id,
            conversation_id=conversation_id,
            number=number,
            action=action,
            target=target,
            payload=payload,
            status=ApprovalStatus.PENDING,
            idempotency_key=idempotency_key,
            thread_id=thread_id,
            expires_at=datetime.now(UTC) + timedelta(hours=hours),
        )
        .on_conflict_do_nothing()
        .returning(ApprovalRequest.id)
    )
    if new_id:
        audit.record(
            db,
            tenant_id,
            actor_id,
            "approval.requested",
            "approval",
            new_id,
            {"action": action.value, "number": number},
        )
        return db.get_one(ApprovalRequest, new_id), True
    same = db.scalar(select(ApprovalRequest).where(ApprovalRequest.idempotency_key == idempotency_key))
    if same:  # replay of the same graph step
        return same, True
    other = db.scalar(
        select(ApprovalRequest).where(
            ApprovalRequest.tenant_id == tenant_id,
            ApprovalRequest.action == action,
            ApprovalRequest.target == target,
            ApprovalRequest.status == ApprovalStatus.PENDING,
        )
    )
    if other is None:
        raise Conflict("The request could not be created. Please try again.")
    return other, False


def decide(db: Session, admin: User, approval_id: uuid.UUID, approve: bool, reason: str | None = None) -> None:
    """Persists a decision. The caller then resumes the workflow."""
    get_scoped(db, ApprovalRequest, approval_id, admin.tenant_id)
    approval = db.get_one(ApprovalRequest, approval_id, with_for_update=True, populate_existing=True)
    if approval.status != ApprovalStatus.PENDING:
        raise Conflict(f"This request was already {approval.status.value.lower()}.")
    if approval.expires_at <= datetime.now(UTC):
        _expire(db, approval)
        db.commit()
        raise Conflict("This request has expired.")
    approval.status = ApprovalStatus.APPROVED if approve else ApprovalStatus.REJECTED
    approval.approver_id = admin.id
    approval.decided_at = datetime.now(UTC)
    approval.rejection_reason = None if approve else reason
    audit.record(
        db,
        admin.tenant_id,
        admin.id,
        "approval.approved" if approve else "approval.rejected",
        "approval",
        approval.id,
    )
    db.commit()


def _expire(db: Session, approval: ApprovalRequest) -> None:
    approval.status = ApprovalStatus.EXPIRED
    approval.decided_at = datetime.now(UTC)
    audit.record(db, approval.tenant_id, None, "approval.expired", "approval", approval.id)


def expire_overdue(db: Session) -> list[uuid.UUID]:
    overdue = db.scalars(
        select(ApprovalRequest)
        .where(ApprovalRequest.status == ApprovalStatus.PENDING, ApprovalRequest.expires_at <= datetime.now(UTC))
        .with_for_update(skip_locked=True)
    ).all()
    for approval in overdue:
        _expire(db, approval)
    db.commit()
    return [a.id for a in overdue]


def _apply(db: Session, approval: ApprovalRequest) -> tuple[bool, str]:
    """Performs the effect inside the caller's transaction, re-validating first."""
    if approval.action == ActionType.UPDATE_ACCOUNT:
        customer = db.get_one(Customer, approval.customer_id)
        for field in ACCOUNT_FIELDS:
            if field in approval.payload.get("changes", {}):
                target = customer.user if field == "full_name" else customer
                setattr(target, field, approval.payload["changes"][field])
        return True, "your account details were updated."

    order = orders.find_for_customer(db, approval.tenant_id, approval.customer_id, approval.target, lock=True)
    if order is None:
        return False, "the order could not be found."
    if approval.action == ActionType.CANCEL_ORDER:
        check = orders.cancel_eligibility(order)
        if not check.eligible:
            return False, check.reason
        order.status = OrderStatus.CANCELLED
        return True, f"order {order.number} was cancelled."

    window = tenant_settings(db, approval.tenant_id).refund_window_days
    # The window is judged when the customer asked, so review delay does not penalise them.
    check = orders.refund_eligibility(db, order, window, as_of=approval.created_at)
    if not check.eligible:
        return False, check.reason
    db.add(Refund(tenant_id=approval.tenant_id, order_id=order.id, approval_id=approval.id, amount=order.total))
    order.status = OrderStatus.REFUNDED
    return True, f"a refund of {order.total:.2f} {order.currency} for {order.number} was recorded."


def execute(db: Session, approval_id: uuid.UUID) -> str:
    """Returns the customer-facing outcome, performing an approved action at most once.

    Reads the decision from the database only; nothing from the model or the resume payload is trusted.
    """
    approval = db.get_one(ApprovalRequest, approval_id, with_for_update=True, populate_existing=True)
    if approval.result:
        db.commit()
        return approval.result
    label = LABELS[approval.action]
    if approval.status == ApprovalStatus.PENDING:
        raise Conflict("The request has not been decided.")
    if approval.status == ApprovalStatus.REJECTED:
        outcome = f"Your {label} request {approval.number} was not approved. Reason: {approval.rejection_reason}"
    elif approval.status == ApprovalStatus.EXPIRED:
        outcome = (
            f"Your {label} request {approval.number} expired before it was reviewed. "
            "Nothing was changed; you can ask again."
        )
    else:
        done, detail = _apply(db, approval)
        if done:
            approval.executed_at = datetime.now(UTC)
            outcome = f"Your {label} request {approval.number} was approved: {detail}"
        else:
            outcome = f"Your {label} request {approval.number} was approved but could not be applied: {detail}"
        audit.record(
            db,
            approval.tenant_id,
            approval.approver_id,
            "approval.executed" if done else "approval.execution_failed",
            "approval",
            approval.id,
        )
    approval.result = outcome[:500]
    db.commit()
    return approval.result


def post_outcome(db: Session, approval_id: uuid.UUID) -> None:
    """Delivers the outcome to the customer and closes the workflow, in one transaction."""
    approval = db.get_one(ApprovalRequest, approval_id, with_for_update=True, populate_existing=True)
    if approval.completed_at or not approval.result:
        db.commit()
        return
    conversation = db.get_one(Conversation, approval.conversation_id)
    conversations.add_message(
        db,
        conversation,
        MessageRole.ASSISTANT,
        approval.result,
        meta={"intent": "approval_result", "approval_number": approval.number},
        dedupe_key=f"result:{approval.id}",
    )
    approval.completed_at = datetime.now(UTC)
    db.commit()
