import uuid

from fastapi import APIRouter, BackgroundTasks, File, Form, UploadFile
from sqlalchemy import select

from app import schemas as s
from app.api.deps import DB, Admin, Paging, Staff
from app.core.config import get_settings
from app.db.models import Document, DocumentChunk, DocumentStatus
from app.rag import ingestion, retrieval
from app.repositories.base import get_scoped, like, paginate

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.post("/documents", response_model=s.DocumentOut, status_code=202)
def upload(
    user: Admin,
    db: DB,
    background: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(None, max_length=200),
):
    data = file.file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    document = ingestion.create_document(db, user, file.filename or "", data, title)
    background.add_task(ingestion.process, document.id)
    return document


@router.get("/documents", response_model=s.Page[s.DocumentOut])
def list_documents(user: Staff, db: DB, paging: Paging, status: DocumentStatus | None = None):
    stmt = select(Document).where(Document.tenant_id == user.tenant_id)
    if status:
        stmt = stmt.where(Document.status == status)
    if paging.q:
        stmt = stmt.where(Document.title.ilike(like(paging.q)))
    rows, total = paginate(
        db,
        stmt,
        paging.page,
        paging.page_size,
        paging.sort,
        {"created_at": Document.created_at, "title": Document.title},
    )
    return s.Page(items=rows, total=total, page=paging.page, page_size=paging.page_size)


@router.get("/documents/{document_id}", response_model=s.DocumentDetailOut)
def get_document(document_id: uuid.UUID, user: Staff, db: DB):
    document = get_scoped(db, Document, document_id, user.tenant_id)
    chunks = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.position)
        .limit(200)
    ).all()
    return s.DocumentDetailOut(
        **s.DocumentOut.model_validate(document).model_dump(),
        chunks=[s.ChunkOut.model_validate(c) for c in chunks],
    )


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, user: Admin, db: DB):
    ingestion.delete_document(db, user, get_scoped(db, Document, document_id, user.tenant_id))


@router.post("/documents/{document_id}/reindex", response_model=s.DocumentOut, status_code=202)
def reindex(document_id: uuid.UUID, user: Admin, db: DB, background: BackgroundTasks):
    document = get_scoped(db, Document, document_id, user.tenant_id)
    if document.status != DocumentStatus.PROCESSING:
        document.status, document.error = DocumentStatus.PENDING, None
        db.commit()
    background.add_task(ingestion.process, document.id)
    return document


@router.post("/search", response_model=list[s.SearchHit])
def search(body: s.SearchIn, user: Staff, db: DB):
    """Retrieval preview for administrators tuning the knowledge base."""
    return [
        s.SearchHit(
            chunk_id=r.chunk_id,
            document_id=r.document_id,
            title=r.title,
            page=r.page,
            score=r.score,
            snippet=r.content[:600],
        )
        for r in retrieval.retrieve(db, user.tenant_id, body.query, body.top_k)
    ]
