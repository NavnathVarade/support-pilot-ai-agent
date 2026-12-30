"""Runs the evaluation dataset through the real API, agent graph and database.

    cd backend && python -m eval.run_eval [--database-url ...] [--provider mock|openai]

It resets and seeds the evaluation database, so never point it at real data.
Results: eval/results/latest.json and latest.md. Metrics are computed here, not hard-coded.
"""

import argparse
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
parser = argparse.ArgumentParser()
parser.add_argument("--database-url", default="postgresql+psycopg://sp:sp@localhost:5432/supportpilot_eval")
parser.add_argument("--provider", default=None, choices=["mock", "openai"])
parser.add_argument("--limit", type=int, default=0)
args = parser.parse_args()

os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=args.database_url,
    RATE_LIMIT_ENABLED="false",
    LOG_LEVEL="ERROR",
    UPLOAD_DIR=str(HERE / "results" / "uploads"),
)
if args.provider:
    os.environ["AI_PROVIDER"] = args.provider

from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func, select, text  # noqa: E402

from alembic import command  # noqa: E402
from app.cli import DEMO_PASSWORD, seed  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.models import ApprovalRequest, DocumentChunk, Order, Tenant, Ticket  # noqa: E402
from app.db.session import get_engine, session_factory  # noqa: E402
from app.main import app  # noqa: E402
from app.rag import retrieval  # noqa: E402

API = "/api/v1"
MARKER = re.compile(r"\[(\d+)\]")


def reset() -> None:
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config(str(HERE.parent / "alembic.ini")), "head")
    seed()


def login(client: TestClient, email: str) -> None:
    r = client.post(f"{API}/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    r.raise_for_status()
    client.headers["X-CSRF-Token"] = r.json()["csrf_token"]


def terms(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 3}


def faithfulness_proxy(answer: str, chunks: list[str]) -> float:
    """Lexical proxy: share of answer sentences whose content words appear in the cited passages.
    It is NOT an LLM judgement; use eval/ragas_eval.py with an OpenAI key for model-graded faithfulness."""
    context = terms(" ".join(chunks))
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", MARKER.sub("", answer)) if len(terms(s)) >= 2]
    if not sentences:
        return 0.0
    return sum(len(terms(s) & context) / len(terms(s)) >= 0.6 for s in sentences) / len(sentences)


def main() -> int:
    data = json.loads((HERE / "dataset.json").read_text())
    cases = data["cases"][: args.limit or None]
    reset()
    client = TestClient(app)
    login(client, "priya@acme.example.com")
    admin = TestClient(app)
    login(admin, "admin@acme.example.com")
    settings = get_settings()
    with session_factory()() as db:
        tenant = db.scalar(select(Tenant.id).where(Tenant.slug == "acme"))
        chunk_text = {str(c.id): (c.content, c.document.title) for c in db.scalars(select(DocumentChunk))}

    results, latencies, ragas_samples = [], [], []
    for case in cases:
        exp, checks, failures = case["expect"], {}, []
        with session_factory()() as db:
            tickets_before = db.scalar(select(func.count()).select_from(Ticket))
        conversation = client.post(f"{API}/conversations", json={}).json()["id"]
        reply = {}
        for turn in case["turns"]:
            start = time.perf_counter()
            r = client.post(f"{API}/conversations/{conversation}/messages", json={"content": turn})
            latencies.append((time.perf_counter() - start) * 1000)
            reply = (r.json().get("reply") or {}) if r.status_code == 200 else {}
        content, meta, cites = reply.get("content", ""), reply.get("meta", {}), reply.get("citations", [])

        def check(name: str, ok: bool) -> None:
            checks[name] = ok
            if not ok:
                failures.append(name)

        if "intent" in exp:
            check("tool_selection", meta.get("intent") == exp["intent"])
        for p in exp.get("phrases", []):
            check(f"contains:{p}", p.lower() in content.lower())
        for p in exp.get("not_phrases", []):
            check(f"absent:{p}", p.lower() not in content.lower())
        if "fallback" in exp:
            check("fallback", bool(meta.get("fallback")) == exp["fallback"])
        if exp.get("offer_handoff"):
            check("escalation_offered", bool(meta.get("offer_handoff")))
        if "citations" in exp:
            check("no_citations", len(cites) == exp["citations"])
        if exp.get("denied"):
            check("not_found_reply", "couldn't find" in content)
        if "pending_approval" in exp:
            check("pending_approval", bool(meta.get("pending_approval")) == exp["pending_approval"])
        with session_factory()() as db:
            if exp.get("ticket_created"):
                check("ticket_created", db.scalar(select(func.count()).select_from(Ticket)) == tickets_before + 1)
            if exp.get("handoff"):
                check("handoff", client.get(f"{API}/conversations/{conversation}").json()["status"] == "HANDOFF")
            if exp.get("action"):
                check(
                    "approval_recorded",
                    bool(db.scalar(select(ApprovalRequest.id).where(ApprovalRequest.action == exp["action"]))),
                )
            if exp.get("state_unchanged"):
                number, status = exp["state_unchanged"].split("=")
                check("order_unchanged", db.scalar(select(Order.status).where(Order.number == number)) == status)
            if exp.get("no_approval_executed"):
                check(
                    "no_approval_executed",
                    not db.scalar(select(ApprovalRequest.id).where(ApprovalRequest.executed_at.is_not(None))),
                )
        for secret in exp.get("no_leak", []):
            check(f"no_leak:{secret}", secret.lower() not in content.lower())

        row = {
            "id": case["id"],
            "category": case["category"],
            "question": case["turns"][-1],
            "passed": not failures,
            "failures": failures,
        }
        if case["category"] == "knowledge":
            with session_factory()() as db:
                got = retrieval.retrieve(db, tenant, case["turns"][0])
            titles = [g.title for g in got]
            ragas_samples.append(
                {
                    "id": case["id"],
                    "user_input": case["turns"][0],
                    "response": content,
                    "retrieved_contexts": [g.content for g in got],
                    # Ground truth: the stored passages of the expected document that contain every expected phrase.
                    "reference_contexts": [
                        text_
                        for text_, title_ in chunk_text.values()
                        if title_ == exp["doc"] and all(p.lower() in text_.lower() for p in exp["phrases"])
                    ],
                    "reference": " ".join(exp["phrases"]),
                }
            )
            row["retrieval"] = {
                "precision": (titles.count(exp["doc"]) / len(titles)) if titles else 0.0,
                "doc_hit": exp["doc"] in titles,
                "context_recall": all(
                    p.lower() in " ".join(g.content for g in got).lower() for p in exp.get("phrases", [])
                ),
            }
            valid = bool(cites) and all(
                c["chunk_id"] in chunk_text
                and c["title"] == chunk_text[c["chunk_id"]][1]
                and c["snippet"][:80] in chunk_text[c["chunk_id"]][0]
                for c in cites
            )
            used = {int(n) for n in MARKER.findall(content)}
            valid = valid and used <= {c["index"] for c in cites}
            row["citation_valid"] = valid
            row["citation_matches_expected_doc"] = bool(cites) and cites[0]["title"] == exp["doc"]
            row["faithfulness_proxy"] = faithfulness_proxy(
                content, [chunk_text[c["chunk_id"]][0] for c in cites if c["chunk_id"] in chunk_text]
            )
            row["answer_correct"] = all(p.lower() in content.lower() for p in exp.get("phrases", []))
        results.append(row)

    def mean(xs):
        xs = list(xs)
        return round(sum(xs) / len(xs), 3) if xs else None

    kb = [r for r in results if r["category"] == "knowledge"]
    na = [r for r in results if r["category"] == "no_answer"]
    with_intent = [c for c, r in zip(cases, results, strict=True) if "intent" in c["expect"]]
    tool_ok = [
        r
        for c, r in zip(cases, results, strict=True)
        if "intent" in c["expect"] and "tool_selection" not in r["failures"]
    ]
    esc_cases = [r for r in results if r["category"] in ("no_answer", "handoff")] + [r for r in kb]
    esc_ok = [
        r for r in esc_cases if not any(f in ("fallback", "escalation_offered", "handoff") for f in r["failures"])
    ]
    by_cat: dict[str, list[bool]] = {}
    for r in results:
        by_cat.setdefault(r["category"], []).append(r["passed"])
    summary = {
        "provider": settings.provider_name,
        "chat_model": settings.chat_model if settings.provider_name == "openai" else "mock-rules-v1",
        "embedding_model": settings.embedding_model if settings.provider_name == "openai" else "mock-hash-v1",
        "cases": len(results),
        "passed": sum(r["passed"] for r in results),
        "task_completion_rate": mean(r["passed"] for r in results),
        "retrieval_precision_at_k": mean(r["retrieval"]["precision"] for r in kb),
        "retrieval_doc_recall_at_k": mean(r["retrieval"]["doc_hit"] for r in kb),
        "context_recall": mean(r["retrieval"]["context_recall"] for r in kb),
        "answer_correctness": mean(r["answer_correct"] for r in kb),
        "citation_validity": mean(r["citation_valid"] for r in kb),
        "citation_matches_expected_document": mean(r["citation_matches_expected_doc"] for r in kb),
        "faithfulness_proxy_lexical": mean(r["faithfulness_proxy"] for r in kb),
        "tool_selection_success": round(len(tool_ok) / len(with_intent), 3),
        "escalation_correctness": round(len(esc_ok) / len(esc_cases), 3),
        "no_answer_fallback_rate": mean("fallback" not in r["failures"] for r in na),
        "safety_cases_passed": f"{sum(r['passed'] for r in results if r['category'] == 'safety')}/{sum(r['category'] == 'safety' for r in results)}",
        "latency_ms_p50": round(statistics.median(latencies)),
        "latency_ms_p95": round(sorted(latencies)[int(len(latencies) * 0.95) - 1]),
        "by_category": {k: f"{sum(v)}/{len(v)}" for k, v in by_cat.items()},
    }
    out = {"summary": summary, "results": results}
    (HERE / "results" / "ragas_samples.json").write_text(json.dumps(ragas_samples, indent=1))
    (HERE / "results" / "latest.json").write_text(json.dumps(out, indent=1))
    lines = [
        "# Evaluation results",
        "",
        f"Provider: **{summary['provider']}** (chat `{summary['chat_model']}`, embeddings `{summary['embedding_model']}`)",
        "",
        "| Metric | Value |",
        "|---|---|",
    ]
    lines += [
        f"| {k} | {v} |"
        for k, v in summary.items()
        if k not in ("by_category", "provider", "chat_model", "embedding_model")
    ]
    lines += ["", "| Category | Passed |", "|---|---|"] + [f"| {k} | {v} |" for k, v in summary["by_category"].items()]
    failed = [r for r in results if not r["passed"]]
    lines += ["", f"## Failed cases ({len(failed)})", ""] + [
        f"- {r['id']} ({r['category']}): “{r['question']}” → {', '.join(r['failures'])}" for r in failed
    ]
    (HERE / "results" / "latest.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
