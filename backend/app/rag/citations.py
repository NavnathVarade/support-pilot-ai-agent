import re
from typing import Any

from app.rag.retrieval import Retrieved

MARKER = re.compile(r"\[(\d{1,3})\]")


def finalize(answer: str, sources: list[Retrieved]) -> tuple[str, list[dict[str, Any]]]:
    """Keeps only markers that point at retrieved sources, renumbered in order of appearance.

    Citation metadata comes from the database rows, never from model text.
    """
    order: dict[int, int] = {}

    def replace(match: re.Match[str]) -> str:
        original = int(match.group(1))
        if not 1 <= original <= len(sources):
            return ""
        order.setdefault(original, len(order) + 1)
        return f"[{order[original]}]"

    text = re.sub(r" +([.,!?])", r"\1", MARKER.sub(replace, answer)).strip()
    citations = [
        {
            "index": new,
            "document_id": str(sources[old - 1].document_id),
            "chunk_id": str(sources[old - 1].chunk_id),
            "title": sources[old - 1].title,
            "page": sources[old - 1].page,
            "score": sources[old - 1].score,
            "snippet": sources[old - 1].content[:600],
        }
        for old, new in order.items()
    ]
    return text, citations
