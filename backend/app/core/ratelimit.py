import hashlib
import time

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import RateLimited
from app.db.models import RateLimit


def hit(db: Session, bucket: str, subject: str, limit: int, window_seconds: int = 60) -> None:
    """Fixed-window counter stored in PostgreSQL so it holds across workers. Commits immediately."""
    if not get_settings().rate_limit_enabled:
        return
    key = f"{bucket}:{hashlib.sha256(subject.encode()).hexdigest()[:40]}"
    window = int(time.time() // window_seconds * window_seconds)
    stmt = (
        insert(RateLimit)
        .values(key=key, window_start=window, count=1)
        .on_conflict_do_update(index_elements=["key", "window_start"], set_={"count": RateLimit.count + 1})
        .returning(RateLimit.count)
    )
    count = db.execute(stmt).scalar_one()
    if count == 1:
        db.execute(delete(RateLimit).where(RateLimit.key == key, RateLimit.window_start < window))
    db.commit()
    if count > limit:
        raise RateLimited("Too many requests. Please wait a moment and try again.")
