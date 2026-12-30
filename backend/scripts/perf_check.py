"""Performance checks against a disposable database. Prints measured numbers only.

python -m scripts.perf_check index   # HNSW usage and retrieval latency over synthetic chunks
python -m scripts.perf_check load    # concurrent HTTP load against a running API (needs --base-url)
"""

import argparse
import os
import random
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=["index", "load"])
parser.add_argument("--database-url", default="postgresql+psycopg://sp:sp@localhost:5432/supportpilot_eval")
parser.add_argument("--base-url", default="http://localhost:8000")
parser.add_argument("--chunks", type=int, default=30000)
args = parser.parse_args()
os.environ.setdefault("DATABASE_URL", args.database_url)
os.environ.setdefault("ENVIRONMENT", "test")


def pct(xs: list[float], p: float) -> float:
    return round(sorted(xs)[max(0, int(len(xs) * p) - 1)], 1)


def index_check() -> None:
    from sqlalchemy import select, text

    from app.ai.factory import get_embeddings
    from app.db.models import Document, DocumentChunk, Tenant
    from app.db.session import session_factory
    from app.rag import retrieval

    embedder = get_embeddings()
    with session_factory()() as db:
        acme = db.scalar(select(Tenant.id).where(Tenant.slug == "acme"))
        other = uuid.uuid4()
        db.execute(
            text("INSERT INTO tenants (id, slug, name, settings) VALUES (:i, 'bulk', 'Bulk', '{}')"), {"i": other}
        )
        doc = Document(
            tenant_id=other,
            title="bulk",
            filename="b.txt",
            extension="txt",
            size_bytes=1,
            sha256="b" * 64,
            status="READY",
        )
        db.add(doc)
        db.flush()
        words = [
            "refund",
            "shipping",
            "warranty",
            "battery",
            "password",
            "order",
            "ticket",
            "delivery",
            "account",
            "support",
            "payment",
            "device",
            "cable",
        ]
        rng = random.Random(1)
        texts = [" ".join(rng.choices(words, k=40)) + f" item{i}" for i in range(args.chunks)]
        t0 = time.time()
        vectors = []
        for start in range(0, len(texts), 2000):
            vectors += embedder.embed(texts[start : start + 2000])
        for start in range(0, len(texts), 2000):
            db.add_all(
                DocumentChunk(
                    tenant_id=other,
                    document_id=doc.id,
                    position=start + i,
                    content=t,
                    token_count=40,
                    embedding_model=embedder.model,
                    embedding=v,
                )
                for i, (t, v) in enumerate(zip(texts[start : start + 2000], vectors[start : start + 2000], strict=True))
            )
            db.flush()
        db.commit()
        print(f"inserted {args.chunks} chunks for a second tenant in {time.time() - t0:.1f}s")
        db.execute(text("ANALYZE document_chunks"))
        vec = "[" + ",".join(f"{x:.5f}" for x in embedder.embed(["refund window for delivery"])[0]) + "]"
        plan = db.execute(
            text(
                f"EXPLAIN (ANALYZE, COSTS OFF) SELECT id FROM document_chunks WHERE tenant_id = :t ORDER BY embedding <=> '{vec}' LIMIT 20"
            ),
            {"t": other},
        ).all()
        print("\n".join(r[0] for r in plan if "Index" in r[0] or "Execution" in r[0] or "Scan" in r[0]))
        from app.core.config import get_settings

        for hybrid in (True, False):
            get_settings().rag_hybrid = hybrid
            for label, tenant in (("small tenant (seed documents)", acme), ("large tenant (bulk)", other)):
                times = []
                for q in (
                    "refund window for delivery",
                    "express shipping cost",
                    "warranty claim ticket",
                    "reset password link",
                ):
                    for _ in range(10):
                        t = time.perf_counter()
                        got = retrieval.retrieve(db, tenant, q)
                        times.append((time.perf_counter() - t) * 1000)
                        db.rollback()
                print(
                    f"retrieve() hybrid={hybrid} {label}: p50={pct(times, 0.5)} ms p95={pct(times, 0.95)} ms (hits: {len(got)})"
                )
        db.execute(text("DELETE FROM tenants WHERE id = :i"), {"i": other})
        db.commit()


def load_check() -> None:
    def session(email: str) -> httpx.Client:
        c = httpx.Client(base_url=args.base_url + "/api/v1", timeout=60, trust_env=False)
        r = c.post("/auth/login", json={"email": email, "password": "DemoPass123!"})
        r.raise_for_status()
        c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
        return c

    def timed(fn):
        t = time.perf_counter()
        r = fn()
        return r.status_code, (time.perf_counter() - t) * 1000

    users = [session("priya@acme.example.com") for _ in range(8)]
    for name, workers, total, call in (
        ("GET /orders", 16, 400, lambda i: users[i % 8].get("/orders")),
        ("GET /auth/me", 16, 400, lambda i: users[i % 8].get("/auth/me")),
    ):
        t0 = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            out = list(pool.map(lambda i: timed(lambda: call(i)), range(total)))
        wall = time.perf_counter() - t0
        ms = [m for _, m in out]
        errors = sum(s != 200 for s, _ in out)
        print(
            f"{name}: {total} requests, {workers} concurrent, {total / wall:.0f} req/s, p50={pct(ms, 0.5)} ms p95={pct(ms, 0.95)} ms, errors={errors}"
        )

    conversations = [u.post("/conversations", json={}).json()["id"] for u in users]
    questions = [
        "How long does standard shipping take?",
        "What is your refund window?",
        "Where is order ORD-1001?",
        "Show my order history",
    ]

    def chat(i: int):
        u = users[i % 8]
        return timed(
            lambda: u.post(f"/conversations/{conversations[i % 8]}/messages", json={"content": questions[i % 4]})
        )

    t0 = time.perf_counter()
    with ThreadPoolExecutor(8) as pool:
        out = list(pool.map(chat, range(80)))
    wall = time.perf_counter() - t0
    ms = [m for _, m in out]
    print(
        f"POST message (full agent run): 80 requests, 8 concurrent, {80 / wall:.1f} req/s, p50={pct(ms, 0.5)} ms p95={pct(ms, 0.95)} ms, errors={sum(s != 200 for s, _ in out)}"
    )


if __name__ == "__main__":
    (index_check if args.mode == "index" else load_check)()
    sys.exit(0)
