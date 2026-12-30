import uuid

from fastapi import APIRouter
from sqlalchemy import select

from app import schemas as s
from app.agent import runner
from app.api import serialize
from app.api.deps import DB, Admin, Paging
from app.db.models import ActionType, ApprovalRequest, ApprovalStatus, User
from app.repositories.base import get_scoped, like, paginate
from app.services import approvals

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _out(db: DB, approval: ApprovalRequest) -> s.ApprovalOut:
    approver = db.get(User, approval.approver_id) if approval.approver_id else None
    return serialize.approval(approval, approver.full_name if approver else None)


@router.get("", response_model=s.Page[s.ApprovalOut])
def list_approvals(
    user: Admin, db: DB, paging: Paging, status: ApprovalStatus | None = None, action: ActionType | None = None
):
    stmt = select(ApprovalRequest).where(ApprovalRequest.tenant_id == user.tenant_id)
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    if action:
        stmt = stmt.where(ApprovalRequest.action == action)
    if paging.q:
        stmt = stmt.where(ApprovalRequest.number.ilike(like(paging.q)))
    rows, total = paginate(
        db,
        stmt,
        paging.page,
        paging.page_size,
        paging.sort,
        {"created_at": ApprovalRequest.created_at, "expires_at": ApprovalRequest.expires_at},
    )
    return s.Page(items=[_out(db, a) for a in rows], total=total, page=paging.page, page_size=paging.page_size)


@router.get("/{approval_id}", response_model=s.ApprovalOut)
def get_approval(approval_id: uuid.UUID, user: Admin, db: DB):
    return _out(db, get_scoped(db, ApprovalRequest, approval_id, user.tenant_id))


def _decide(db: DB, user: User, approval_id: uuid.UUID, approve: bool, reason: str | None = None):
    approvals.decide(db, user, approval_id, approve, reason)
    runner.resume(approval_id)  # if this fails, recovery completes it later
    db.expire_all()
    return _out(db, get_scoped(db, ApprovalRequest, approval_id, user.tenant_id))


@router.post("/{approval_id}/approve", response_model=s.ApprovalOut)
def approve(approval_id: uuid.UUID, user: Admin, db: DB):
    return _decide(db, user, approval_id, True)


@router.post("/{approval_id}/reject", response_model=s.ApprovalOut)
def reject(approval_id: uuid.UUID, body: s.RejectIn, user: Admin, db: DB):
    return _decide(db, user, approval_id, False, body.reason)
