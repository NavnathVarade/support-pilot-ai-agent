import hashlib
import logging
import shutil
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePath

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.factory import get_embeddings
from app.core.config import get_settings
from app.core.errors import AppError, Conflict
from app.db.models import Document, DocumentChunk, DocumentStatus, User
from app.db.session import session_factory
from app.rag import chunking, loaders
from app.services import audit

log = logging.getLogger(__name__)


def storage_path(document: Document) -> Path:
    # Built only from server-generated IDs; the user's filename never touches the filesystem.
    return get_settings().upload_dir / str(document.tenant_id) / f"{document.id}.{document.extension}"


def create_document(db: Session, user: User, filename: str, data: bytes, title: str | None) -> Document:
    extension = loaders.validate(filename, data)
    digest = hashlib.sha256(data).hexdigest()
    clean_name = PurePath(filename.replace("\\", "/")).name[:255]
    if db.scalar(select(Document.id).where(Document.tenant_id == user.tenant_id, Document.sha256 == digest)):
        raise Conflict("This document has already been uploaded.")
    document = Document(
        id=uuid.uuid4(),
        tenant_id=user.tenant_id,
        uploaded_by=user.id,
        title=(title or PurePath(clean_name).stem).strip()[:200] or "Untitled",
        filename=clean_name,
        extension=extension,
        size_bytes=len(data),
        sha256=digest,
        status=DocumentStatus.PENDING,
    )
    path = storage_path(document)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    db.add(document)
    audit.record(db, user.tenant_id, user.id, "document.uploaded", "document", document.id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        path.unlink(missing_ok=True)
        raise Conflict("This document has already been uploaded.") from exc
    return document


def process(document_id: uuid.UUID) -> None:
    """Extract, split, embed and store. Replaces previous chunks atomically. Safe to repeat."""
    settings = get_settings()
    with session_factory()() as db:
        # Claim the job so two workers cannot process the same document.
        stale = datetime.now(UTC) - timedelta(minutes=10)
        claimed = db.execute(
            update(Document)
            .where(
                Document.id == document_id,
                (Document.status != DocumentStatus.PROCESSING) | (Document.updated_at < stale),
            )
            .values(status=DocumentStatus.PROCESSING, error=None, updated_at=datetime.now(UTC))
            .returning(Document.id)
        ).first()
        db.commit()
        if not claimed:
            return
        document = db.get_one(Document, document_id)
        try:
            segments = loaders.extract(storage_path(document).read_bytes(), document.extension)
            chunks = chunking.split(segments, settings.chunk_size_tokens, settings.chunk_overlap_tokens)
            embedder = get_embeddings()
            vectors = embedder.embed([c.content for c in chunks])
            db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document.id))
            db.add_all(
                DocumentChunk(
                    tenant_id=document.tenant_id,
                    document_id=document.id,
                    position=i,
                    page=c.page,
                    content=c.content,
                    token_count=c.tokens,
                    embedding_model=embedder.model,
                    embedding=v,
                )
                for i, (c, v) in enumerate(zip(chunks, vectors, strict=True))
            )
            document.status, document.chunk_count = DocumentStatus.READY, len(chunks)
            db.commit()
        except Exception as exc:
            db.rollback()
            log.exception("document processing failed", extra={"data": {"document_id": str(document_id)}})
            message = exc.message if isinstance(exc, AppError) else "Processing failed. Try re-indexing."
            db.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(status=DocumentStatus.FAILED, error=message[:500])
            )
            db.commit()


def delete_document(db: Session, user: User, document: Document) -> None:
    path = storage_path(document)
    audit.record(db, user.tenant_id, user.id, "document.deleted", "document", document.id)
    db.delete(document)  # chunks cascade
    db.commit()
    path.unlink(missing_ok=True)


def recover_interrupted() -> int:
    """Re-runs documents left PENDING or stuck PROCESSING by a restart."""
    stale = datetime.now(UTC) - timedelta(minutes=10)
    with session_factory()() as db:
        ids = db.scalars(
            select(Document.id).where(
                (Document.status == DocumentStatus.PENDING)
                | ((Document.status == DocumentStatus.PROCESSING) & (Document.updated_at < stale))
            )
        ).all()
    for document_id in ids:
        process(document_id)
    return len(ids)


def purge_uploads() -> None:
    shutil.rmtree(get_settings().upload_dir, ignore_errors=True)
