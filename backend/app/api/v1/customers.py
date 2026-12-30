import uuid

from fastapi import APIRouter
from sqlalchemy import func, or_, select
from sqlalchemy.orm import contains_eager

from app import schemas as s
from app.api import serialize
from app.api.deps import DB, CurrentUser, Paging, Staff, customer_of
from app.db.models import Conversation, Customer, Order, OrderStatus, Role, Ticket, User
from app.repositories.base import get_scoped, like, paginate
from app.services import orders as order_service

router = APIRouter()


@router.get("/customers", response_model=s.Page[s.CustomerOut], tags=["customers"])
def list_customers(user: Staff, db: DB, paging: Paging):
    stmt = (
        select(Customer)
        .join(Customer.user)
        .options(contains_eager(Customer.user))
        .where(Customer.tenant_id == user.tenant_id)
    )
    if paging.q:
        term = like(paging.q)
        stmt = stmt.where(or_(User.full_name.ilike(term), User.email.ilike(term), Customer.company.ilike(term)))
    rows, total = paginate(db, stmt, paging.page, paging.page_size, paging.sort, {"created_at": Customer.created_at})
    return s.Page(
        items=[serialize.customer(c) for c in rows], total=total, page=paging.page, page_size=paging.page_size
    )


@router.get("/customers/{customer_id}", response_model=s.CustomerDetailOut, tags=["customers"])
def get_customer(customer_id: uuid.UUID, user: CurrentUser, db: DB):
    filters = {"user_id": user.id} if user.role == Role.CUSTOMER else {}
    customer = get_scoped(db, Customer, customer_id, user.tenant_id, **filters)
    count = lambda model: db.scalar(  # noqa: E731
        select(func.count()).select_from(model).where(model.customer_id == customer.id)
    )
    return s.CustomerDetailOut(
        **serialize.customer(customer).model_dump(),
        orders=[s.OrderOut.model_validate(o) for o in order_service.history(db, user.tenant_id, customer.id, 50)],
        ticket_count=count(Ticket),
        conversation_count=count(Conversation),
    )


@router.get("/orders", response_model=s.Page[s.OrderOut], tags=["orders"])
def list_orders(
    user: CurrentUser,
    db: DB,
    paging: Paging,
    status: OrderStatus | None = None,
    customer_id: uuid.UUID | None = None,
):
    stmt = select(Order).where(Order.tenant_id == user.tenant_id)
    if user.role == Role.CUSTOMER:
        stmt = stmt.where(Order.customer_id == customer_of(db, user).id)
    elif customer_id:
        stmt = stmt.where(Order.customer_id == customer_id)
    if status:
        stmt = stmt.where(Order.status == status)
    if paging.q:
        stmt = stmt.where(Order.number.ilike(like(paging.q)))
    sort = "-placed_at" if paging.sort == "-created_at" else paging.sort
    rows, total = paginate(
        db, stmt, paging.page, paging.page_size, sort, {"placed_at": Order.placed_at, "total": Order.total}
    )
    return s.Page(items=rows, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/orders/{order_id}", response_model=s.OrderOut, tags=["orders"])
def get_order(order_id: uuid.UUID, user: CurrentUser, db: DB):
    filters = {"customer_id": customer_of(db, user).id} if user.role == Role.CUSTOMER else {}
    return get_scoped(db, Order, order_id, user.tenant_id, **filters)
