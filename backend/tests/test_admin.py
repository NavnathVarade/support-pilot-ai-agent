from contextlib import nullcontext

from fastapi.testclient import TestClient

from app.main import app
from app.observability import tracing


def test_dashboard_metrics_come_from_real_rows(make_api):
    admin, priya = make_api("admin"), make_api("priya")
    before = admin.get("/analytics/overview").json()
    assert before["customers"] == 2 and before["open_tickets"] == 2 and before["documents_ready"] == 4
    conversation = priya.conversation()
    priya.say(conversation, "Where is ORD-1001?")
    priya.say(conversation, "Open a ticket for a faulty cable")
    priya.say(conversation, "Do you sponsor marathon runners in Antarctica?")
    after = admin.get("/analytics/overview").json()
    assert after["open_tickets"] == 3 and after["conversations"] == 1 and after["messages"] == 6

    tickets = admin.get("/analytics/tickets?days=7").json()
    assert len(tickets["created_per_day"]) == 7
    assert tickets["created_per_day"][-1]["count"] == 4 and tickets["by_status"]["OPEN"] == 2

    agent = admin.get("/analytics/agent").json()
    assert agent["runs"] == 3 and agent["by_status"] == {"ok": 2, "fallback": 1}
    assert {t["name"] for t in agent["tools"]} == {"get_order_status", "create_support_ticket"}
    assert agent["p95_latency_ms"] >= 0


def test_empty_tenant_analytics(make_api):
    admin = make_api("globex_admin")
    agent = admin.get("/analytics/agent").json()
    assert agent["runs"] == 0 and agent["avg_latency_ms"] is None


def test_events_audit_settings_and_status(make_api):
    admin, priya = make_api("admin"), make_api("priya")
    priya.say(priya.conversation(), "Show my order history")
    events = admin.get("/agent-events?kind=tool").json()
    assert events["items"][0]["name"] == "get_order_history"
    assert admin.get("/audit-logs?q=auth.login").json()["total"] >= 2
    assert admin.patch("/settings", json={"refund_window_days": 5}).json()["refund_window_days"] == 5
    assert "5-day refund window" in priya.say(priya.conversation(), "Please refund ORD-1001")["content"]
    assert admin.patch("/settings", json={"refund_window_days": -1}).status_code == 422
    status = admin.get("/system/status").json()
    assert status["ai_provider"] == "mock" and status["langfuse"] is False


def test_staff_provisioning_and_deactivation(make_api):
    admin = make_api("admin")
    body = {"email": "new.agent@example.com", "password": "Str0ngPassword!", "full_name": "N", "role": "SUPPORT_AGENT"}
    created = admin.post("/users/staff", json=body)
    assert created.status_code == 201
    agent = make_api().login("new.agent@example.com", "Str0ngPassword!")
    assert agent.get("/customers").status_code == 200
    assert admin.patch(f"/users/{created.json()['id']}", json={"is_active": False}).status_code == 200
    assert agent.get("/customers").status_code == 401
    assert admin.post("/users/staff", json={**body, "role": "CUSTOMER"}).status_code == 422


def test_health_ready_and_security_headers():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}
        ready = client.get("/ready")
        assert ready.status_code == 200 and ready.json()["status"] == "ready"
        assert ready.headers["x-content-type-options"] == "nosniff"
        assert client.get("/health", headers={"X-Request-ID": "abc123def456"}).headers["x-request-id"] == "abc123def456"


def test_tracing_sends_metadata_only(make_api, monkeypatch):
    spans = []

    class FakeLangfuse:
        def start_as_current_observation(self, **kwargs):
            spans.append(kwargs)
            return nullcontext()

        def flush(self):
            pass

    monkeypatch.setattr(tracing, "_client", lambda: FakeLangfuse())
    priya = make_api("priya")
    priya.say(priya.conversation(), "Where is ORD-1001?")
    assert {s["name"] for s in spans} == {"agent.run", "tool.get_order_status"}
    assert all(set(s["metadata"]) == {"run_id"} for s in spans)


def test_tracing_failure_does_not_break_requests(make_api, monkeypatch):
    class Broken:
        def start_as_current_observation(self, **kwargs):
            raise RuntimeError("langfuse down")

    monkeypatch.setattr(tracing, "_client", lambda: Broken())
    priya = make_api("priya")
    assert "ORD-1001" in priya.say(priya.conversation(), "Where is ORD-1001?")["content"]


def test_oversized_bodies_are_rejected_even_when_chunked(make_api):
    api = make_api("admin")

    def chunks():
        for _ in range(12):  # 12 MB, no Content-Length header
            yield b"x" * (1024 * 1024)

    assert (
        api.http.post(
            "/api/v1/knowledge/documents", content=chunks(), headers={"content-type": "multipart/form-data; boundary=x"}
        ).status_code
        == 413
    )
    declared = api.http.post(
        "/api/v1/knowledge/documents",
        content=b"x" * (12 * 1024 * 1024),
        headers={"content-type": "multipart/form-data; boundary=x"},
    )
    assert declared.status_code == 413 and declared.json()["error"]["code"] == "payload_too_large"
    assert api.get("/auth/me").status_code == 200  # the server is still healthy
