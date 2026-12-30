"""Optional Langfuse tracing. Only metadata is sent: never message text or customer data."""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from app.core.config import get_settings

log = logging.getLogger(__name__)


@lru_cache
def _client() -> Any | None:
    settings = get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return None
    from langfuse import Langfuse

    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key.get_secret_value(),
        host=settings.langfuse_host,
    )


def enabled() -> bool:
    return _client() is not None


@contextmanager
def span(name: str, **metadata: Any) -> Iterator[None]:
    client = _client()
    context = None
    if client is not None:
        try:
            context = client.start_as_current_observation(name=name, as_type="span", metadata=metadata)
            context.__enter__()
        except Exception:
            log.warning("tracing unavailable")
            context = None
    start = time.perf_counter()
    try:
        yield
    finally:
        if context is not None:
            try:
                context.__exit__(None, None, None)
            except Exception:
                log.warning("tracing export failed")
        log.debug("span", extra={"data": {"span": name, "ms": int((time.perf_counter() - start) * 1000)}})


def flush() -> None:
    client = _client()
    if client is not None:
        client.flush()
