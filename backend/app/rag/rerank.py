from functools import lru_cache
from typing import Any, Protocol

from app.core.config import get_settings


class Reranker(Protocol):
    def rerank(self, query: str, passages: list[str]) -> list[float] | None:
        """Higher is better. None keeps the retrieval order."""


class NoReranker:
    def rerank(self, query: str, passages: list[str]) -> list[float] | None:
        return None


class CrossEncoderReranker:
    """BGE (or any cross-encoder) reranking via sentence-transformers; see requirements-rerank.txt."""

    def __init__(self, model_name: str, model: Any | None = None):
        if model is None:
            try:
                from sentence_transformers import CrossEncoder
            except ImportError as exc:  # pragma: no cover - optional dependency
                raise RuntimeError("RERANKER=bge needs: pip install -r requirements-rerank.txt") from exc
            model = CrossEncoder(model_name)
        self.model = model

    def rerank(self, query: str, passages: list[str]) -> list[float] | None:
        return [float(s) for s in self.model.predict([(query, p) for p in passages])]


@lru_cache
def get_reranker() -> Reranker:
    settings = get_settings()
    if settings.reranker == "bge":
        return CrossEncoderReranker(settings.reranker_model)
    return NoReranker()
