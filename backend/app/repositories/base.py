import uuid
from collections.abc import Mapping, Sequence
from typing import Any, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.core.errors import Invalid, NotFound
from app.db.models import Base

M = TypeVar("M", bound=Base)


def get_scoped[M: Base](db: Session, model: type[M], entity_id: uuid.UUID, tenant_id: uuid.UUID, **filters: Any) -> M:
    """Fetch by id within a tenant (and any extra owner filters). Not-yours looks like not-found."""
    stmt = select(model).where(model.id == entity_id, model.tenant_id == tenant_id)  # type: ignore[attr-defined]
    for name, value in filters.items():
        stmt = stmt.where(getattr(model, name) == value)
    entity = db.scalar(stmt)
    if entity is None:
        raise NotFound(f"{model.__name__} not found.")
    return entity


def paginate(
    db: Session,
    stmt: Select[Any],
    page: int,
    page_size: int,
    sort: str,
    sortable: Mapping[str, InstrumentedAttribute[Any]],
) -> tuple[Sequence[Any], int]:
    """`sort` is a whitelisted column name, prefixed with '-' for descending."""
    column = sortable.get(sort.lstrip("-"))
    if column is None:
        raise Invalid(f"Cannot sort by '{sort}'. Allowed: {', '.join(sortable)}")
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    order = column.desc() if sort.startswith("-") else column.asc()
    id_column = column.class_.id
    rows = db.scalars(stmt.order_by(order, id_column).offset((page - 1) * page_size).limit(page_size))
    return rows.unique().all(), total


def like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
