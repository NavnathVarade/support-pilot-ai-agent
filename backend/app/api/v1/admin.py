import uuid

from fastapi import APIRouter, Query
from sqlalchemy import select, text

from app import schemas as s
from app.api.deps import DB, Admin, Paging, Staff
from app.core.config import get_settings
from app.core.errors import Invalid
from app.db.models import AgentEvent, AuditLog, Role, Tenant, User
from app.observability import tracing
from app.repositories.base import get_scoped, like, paginate
from app.services import analytics, audit, auth
from app.services.settings import tenant_settings

router = APIRouter()
Days = Query(14, ge=1, le=90)


@router.get("/analytics/overview", tags=["analytics"])
def overview(user: Admin, db: DB, days: int = Days):
    return analytics.overview(db, user.tenant_id, days)


@router.get("/analytics/tickets", tags=["analytics"])
def ticket_analytics(user: Admin, db: DB, days: int = Days):
    return analytics.tickets(db, user.tenant_id, days)


@router.get("/analytics/agent", tags=["analytics"])
def agent_analytics(user: Admin, db: DB, days: int = Days):
    return analytics.agent(db, user.tenant_id, days)


@router.get("/agent-events", response_model=s.Page[s.AgentEventOut], tags=["admin"])
def agent_events(
    user: Admin,
    db: DB,
    paging: Paging,
    kind: str | None = None,
    status: str | None = None,
    run_id: str | None = None,
):
    stmt = select(AgentEvent).where(AgentEvent.tenant_id == user.tenant_id)
    for column, value in ((AgentEvent.kind, kind), (AgentEvent.status, status), (AgentEvent.run_id, run_id)):
        if value:
            stmt = stmt.where(column == value)
    rows, total = paginate(db, stmt, paging.page, paging.page_size, paging.sort, {"created_at": AgentEvent.created_at})
    return s.Page(items=rows, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/audit-logs", response_model=s.Page[s.AuditOut], tags=["admin"])
def audit_logs(user: Admin, db: DB, paging: Paging):
    stmt = select(AuditLog).where(AuditLog.tenant_id == user.tenant_id)
    if paging.q:
        stmt = stmt.where(AuditLog.action.ilike(like(paging.q)))
    rows, total = paginate(db, stmt, paging.page, paging.page_size, paging.sort, {"created_at": AuditLog.created_at})
    return s.Page(items=rows, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/settings", response_model=s.SettingsOut, tags=["admin"])
def read_settings(user: Admin, db: DB):
    return tenant_settings(db, user.tenant_id)


@router.patch("/settings", response_model=s.SettingsOut, tags=["admin"])
def update_settings(body: s.SettingsIn, user: Admin, db: DB):
    changes = body.model_dump(exclude_none=True)
    tenant = db.get_one(Tenant, user.tenant_id, with_for_update=True)
    tenant.settings = {**tenant.settings, **changes}
    audit.record(db, user.tenant_id, user.id, "settings.updated", "tenant", tenant.id, changes)
    db.commit()
    return tenant_settings(db, user.tenant_id)


@router.get("/system/status", tags=["admin"])
def system_status(user: Admin, db: DB):
    cfg = get_settings()
    return {
        "environment": cfg.environment,
        "ai_provider": cfg.provider_name,
        "chat_model": cfg.chat_model if cfg.provider_name == "openai" else "mock-rules-v1",
        "embedding_model": cfg.embedding_model if cfg.provider_name == "openai" else "mock-hash-v1",
        "hybrid_retrieval": cfg.rag_hybrid,
        "reranker": cfg.reranker,
        "langfuse": tracing.enabled(),
        "smtp": bool(cfg.smtp_host),
        "pgvector": db.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'")),
    }


@router.get("/users/staff", response_model=list[s.UserOut], tags=["users"])
def staff(user: Staff, db: DB):
    return db.scalars(
        select(User).where(User.tenant_id == user.tenant_id, User.role != Role.CUSTOMER).order_by(User.full_name)
    ).all()


@router.post("/users/staff", response_model=s.UserOut, status_code=201, tags=["users"])
def create_staff(body: s.StaffIn, user: Admin, db: DB):
    tenant = db.get_one(Tenant, user.tenant_id)
    created = auth.create_user(db, tenant, body.email, body.password, body.full_name, Role(body.role))
    audit.record(db, user.tenant_id, user.id, "user.staff_provisioned", "user", created.id, {"role": body.role})
    db.commit()
    return created


@router.patch("/users/{user_id}", response_model=s.UserOut, tags=["users"])
def set_active(user_id: uuid.UUID, body: s.UserUpdateIn, user: Admin, db: DB):
    target = get_scoped(db, User, user_id, user.tenant_id)
    if target.id == user.id:
        raise Invalid("You cannot disable your own account.")
    target.is_active = body.is_active
    if not body.is_active:
        auth.revoke_all(db, target.id)
    audit.record(db, user.tenant_id, user.id, "user.active_changed", "user", target.id, {"active": body.is_active})
    db.commit()
    return target
