import logging
import uuid
from typing import Any

from app.db.models import AgentEvent
from app.db.session import session_factory

log = logging.getLogger(__name__)


def record(
    tenant_id: uuid.UUID,
    conversation_id: uuid.UUID,
    run_id: str,
    kind: str,
    name: str,
    status: str,
    latency_ms: int = 0,
    data: dict[str, Any] | None = None,
) -> None:
    """Stores execution metadata. Must never break the customer's request."""
    try:
        with session_factory()() as db:
            db.add(
                AgentEvent(
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    run_id=run_id,
                    kind=kind,
                    name=name,
                    status=status,
                    latency_ms=latency_ms,
                    data=data or {},
                )
            )
            db.commit()
    except Exception:
        log.exception("could not record agent event")
