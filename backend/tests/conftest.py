import io
import os
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="sp-test-"))
os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://sp:sp@localhost:5432/supportpilot_test"),
    AI_PROVIDER="mock",
    UPLOAD_DIR=str(_TMP / "uploads"),
    OUTBOX_DIR=str(_TMP / "outbox"),
    RATE_LIMIT_ENABLED="false",
    LANGFUSE_PUBLIC_KEY="",
    LANGFUSE_SECRET_KEY="",
    SMTP_HOST="",
    LOG_LEVEL="WARNING",
)

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from alembic import command  # noqa: E402
from app.cli import DEMO_PASSWORD, seed  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import get_engine, session_factory  # noqa: E402
from app.main import app  # noqa: E402

API = "/api/v1"
EMAILS = {
    "admin": "admin@acme.example.com",
    "agent": "agent@acme.example.com",
    "priya": "priya@acme.example.com",
    "sam": "sam@acme.example.com",
    "globex_admin": "admin@globex.example.com",
    "gary": "gary@globex.example.com",
}


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    yield


@pytest.fixture(autouse=True)
def _data(_schema):
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables}, checkpoints, checkpoint_blobs, checkpoint_writes CASCADE"))
        for name in ("order_number_seq", "ticket_number_seq", "approval_number_seq"):
            conn.execute(text(f"ALTER SEQUENCE {name} RESTART"))
    seed()
    yield


class Api:
    """A browser-like client: cookie jar plus the CSRF header."""

    def __init__(self, client: TestClient):
        self.http = client

    def login(self, who: str, password: str = DEMO_PASSWORD) -> "Api":
        response = self.http.post(f"{API}/auth/login", json={"email": EMAILS.get(who, who), "password": password})
        assert response.status_code == 200, response.text
        self.http.headers["X-CSRF-Token"] = response.json()["csrf_token"]
        return self

    def get(self, path, **kw):
        return self.http.get(API + path, **kw)

    def post(self, path, **kw):
        return self.http.post(API + path, **kw)

    def patch(self, path, **kw):
        return self.http.patch(API + path, **kw)

    def delete(self, path, **kw):
        return self.http.delete(API + path, **kw)

    def conversation(self) -> str:
        response = self.post("/conversations", json={})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    def say(self, conversation_id: str, content: str) -> dict:
        response = self.post(f"/conversations/{conversation_id}/messages", json={"content": content})
        assert response.status_code == 200, response.text
        return response.json()["reply"]


@pytest.fixture
def make_api():
    clients = []

    def factory(who: str | None = None) -> Api:
        client = TestClient(app, raise_server_exceptions=False)
        clients.append(client)
        api = Api(client)
        return api.login(who) if who else api

    yield factory
    for client in clients:
        client.close()


@pytest.fixture
def db():
    with session_factory()() as session:
        yield session


def make_pdf(text_line: str) -> bytes:
    """A minimal single-page PDF containing one line of text."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text_line}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (number, body))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref))
    return out.getvalue()
