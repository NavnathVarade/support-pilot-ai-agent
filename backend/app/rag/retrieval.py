"""Tenant-filtered top-K retrieval over pgvector (HNSW, cosine), optionally fused with full text."""

import uuid
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy import Text, cast, func, select, text
from sqlalchemy.orm import Session

from app.ai.factory import get_embeddings
from app.core.config import get_settings
from app.db.models import Document, DocumentChunk, DocumentStatus
from app.rag.rerank import get_reranker

RRF_K = 60


@dataclass
class Retrieved:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    page: int | None
    content: str
    score: float  # cosine similarity


@lru_cache
def _pgvector_version(url: str) -> tuple[int, ...]:
    from app.db.session import get_engine

    with get_engine().connect() as conn:
        version = conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'")) or "0"
    return tuple(int(p) for p in version.split("."))


def retrieve(db: Session, tenant_id: uuid.UUID, query: str, top_k: int | None = None) -> list[Retrieved]:
    settings = get_settings()
    embedder = get_embeddings()
    top_k = top_k or settings.rag_top_k
    min_score = settings.rag_min_score if settings.rag_min_score is not None else embedder.default_min_score
    vector = embedder.embed([query])[0]

    db.execute(text("SET LOCAL hnsw.ef_search = 100"))
    if _pgvector_version(settings.database_url) >= (0, 8):
        # Keep scanning the index until enough rows survive the tenant filter.
        db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))

    distance = DocumentChunk.embedding.cosine_distance(vector)
    base = (
        select(DocumentChunk, Document.title, (1 - distance).label("score"))
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.tenant_id == tenant_id,
            Document.tenant_id == tenant_id,
            Document.status == DocumentStatus.READY,
            DocumentChunk.embedding_model == embedder.model,
        )
    )
    vector_rows = db.execute(base.order_by(distance).limit(settings.rag_candidates)).all()
    fused: dict[uuid.UUID, float] = {}
    rows = {}
    for rank, row in enumerate(vector_rows):
        rows[row[0].id] = row
        fused[row[0].id] = 1 / (RRF_K + rank)
    keyword_ids: set[uuid.UUID] = set()
    if settings.rag_hybrid:
        any_term = func.to_tsquery(
            "english", func.replace(cast(func.plainto_tsquery("english", query), Text), "&", "|")
        )
        keyword_rows = db.execute(
            base.where(DocumentChunk.search.op("@@")(any_term))
            .order_by(func.ts_rank_cd(DocumentChunk.search, any_term).desc())
            .limit(settings.rag_candidates)
        ).all()
        for rank, row in enumerate(keyword_rows):
            rows[row[0].id] = row
            keyword_ids.add(row[0].id)
            fused[row[0].id] = fused.get(row[0].id, 0) + 1 / (RRF_K + rank)

    # A keyword hit may pass at a lower similarity; unrelated text passes neither bar.
    ordered = [
        rows[i]
        for i in sorted(fused, key=lambda i: -fused[i])
        if rows[i].score >= (min_score * 0.7 if i in keyword_ids else min_score)
    ]
    results = [
        Retrieved(c.id, c.document_id, title, c.page, c.content, round(float(score), 4)) for c, title, score in ordered
    ]
    scores = get_reranker().rerank(query, [r.content for r in results]) if results else None
    if scores is not None:
        results = [r for _, r in sorted(zip(scores, results, strict=True), key=lambda p: -p[0])]
    return results[:top_k]
