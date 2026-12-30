import json

import pytest
from sqlalchemy import select

from app.agent import graph, nodes, tools
from app.ai.base import ToolCall
from app.ai.mock import MockChat
from app.db.models import AgentEvent, Conversation, Ticket


@pytest.fixture
def chat(make_api):
    api = make_api("priya")
    conversation = api.conversation()

    def say(text):
        return api.say(conversation, text)

    say.api, say.id = api, conversation
    return say


def test_graph_contains_the_required_nodes():
    names = set(graph.get_graph().get_graph().nodes)
    assert {
        "classify_intent",
        "retrieve_knowledge",
        "check_customer",
        "check_order",
        "create_ticket",
        "check_ticket",
        "check_refund_eligibility",
        "request_approval",
        "human_handoff",
        "generate_response",
        "persist_conversation",
    } <= names


def test_policy_question(chat):
    reply = chat("What is your refund window?")
    assert "30 days" in reply["content"] and reply["citations"]
    assert reply["meta"]["intent"] == "search_knowledge_base"


def test_order_status_and_history(chat):
    assert "ORD-1001 is DELIVERED" in chat("Where is order ORD-1001?")["content"]
    history = chat("Show my order history")["content"]
    assert all(n in history for n in ("ORD-1001", "ORD-1002", "ORD-1003", "ORD-1004"))
    assert "ORD-1005" not in history


def test_another_customers_order_is_invisible(chat, db):
    assert "couldn't find order ORD-1005" in chat("Where is order ORD-1005?")["content"]
    assert "couldn't find order ORD-1006" in chat("Please refund ORD-1006")["content"]
    event = db.scalar(select(AgentEvent).where(AgentEvent.name == "get_order_status"))
    assert event.status == "denied"


def test_customer_and_ticket_lookup(chat):
    assert "priya@acme.example.com" in chat("What are my account details?")["content"]
    assert "TCK-1001" in chat("What is the status of my tickets?")["content"]
    assert "couldn't find ticket TCK-1003" in chat("status of TCK-1003")["content"]


def test_ticket_creation(chat, db):
    reply = chat("Please open a ticket about my dock overheating")
    assert "TCK-1004" in reply["content"]
    ticket = db.scalar(select(Ticket).where(Ticket.number == "TCK-1004"))
    assert str(ticket.conversation_id) == chat.id and "overheating" in ticket.subject


def test_retried_request_does_not_repeat_side_effects(chat, db):
    body = {
        "content": "Open a ticket for a scratched lens",
        "client_message_id": "7d444840-9dc0-11d1-b245-5ffdce74fad2",
    }
    first = chat.api.post(f"/conversations/{chat.id}/messages", json=body).json()
    second = chat.api.post(f"/conversations/{chat.id}/messages", json=body).json()
    assert first["reply"]["id"] == second["reply"]["id"]
    assert len(db.scalars(select(Ticket).where(Ticket.subject.ilike("%scratched%"))).all()) == 1


def test_multi_turn_memory(chat, db):
    chat("Where is ORD-1001?")
    reply = chat("Can I get a refund for it?")
    assert "ORD-1001 is eligible" in reply["content"]
    assert db.get(Conversation, chat.id).context["last_order_number"] == "ORD-1001"


def test_missing_order_number_is_asked_for(chat):
    assert "Which order" in chat("Please cancel my order")["content"]
    assert "APR-1001" in chat("ORD-1002")["content"]


def test_ineligible_refund_explains_why(chat):
    assert "window has passed" in chat("Please refund ORD-1004")["content"]
    assert "PROCESSING" in chat("Please refund ORD-1002")["content"]


def test_invalid_tool_arguments_are_not_executed(chat, monkeypatch, db):
    monkeypatch.setattr(MockChat, "select_tool", lambda *a: ToolCall("get_order_status", {"order_number": "1 OR 1=1"}))
    assert "couldn't read the details" in chat("hello")["content"]
    assert db.scalar(select(AgentEvent).where(AgentEvent.kind == "tool")) is None


def test_model_supplied_customer_ids_are_discarded(chat, monkeypatch):
    monkeypatch.setattr(
        MockChat,
        "select_tool",
        lambda *a: ToolCall("get_customer_details", {"customer_id": "someone-else", "tenant_id": "x"}),
    )
    assert "priya@acme.example.com" in chat("show details")["content"]
    for spec in tools.specs():
        assert not {"customer_id", "tenant_id", "user_id"} & set(spec.parameters.get("properties", {}))


def test_unknown_tool_name_falls_back_safely(chat, monkeypatch):
    monkeypatch.setattr(MockChat, "select_tool", lambda *a: ToolCall("delete_database", {}))
    assert chat("How long does express shipping take?")["citations"]


def test_tool_failure_gives_safe_reply_without_retrying_writes(chat, monkeypatch, db):
    calls = []

    def boom(ctx, args):
        calls.append(1)
        raise RuntimeError("database password is hunter2")

    monkeypatch.setitem(tools.HANDLERS, "create_support_ticket", boom)
    reply = chat("Open a ticket for a broken cable")
    assert "couldn't complete" in reply["content"] and "hunter2" not in reply["content"]
    assert len(calls) == 1
    assert db.scalar(select(AgentEvent).where(AgentEvent.kind == "tool")).status == "error"


def test_read_tool_is_retried_once(chat, monkeypatch):
    original, calls = tools.HANDLERS["get_order_history"], []

    def flaky(ctx, args):
        calls.append(1)
        if len(calls) == 1:
            raise ConnectionError("blip")
        return original(ctx, args)

    monkeypatch.setitem(tools.HANDLERS, "get_order_history", flaky)
    assert "ORD-1001" in chat("Show my order history")["content"]
    assert len(calls) == 2


def test_model_outage_falls_back(chat, monkeypatch):
    def down(*args):
        raise TimeoutError

    monkeypatch.setattr(nodes, "get_chat", down)
    reply = chat("What is your refund window?")
    assert reply["meta"]["offer_handoff"] and "couldn't complete" in reply["content"]


def test_streaming_events(chat):
    response = chat.api.post(
        f"/conversations/{chat.id}/messages",
        json={"content": "How long does standard shipping take?"},
        headers={"Accept": "text/event-stream"},
    )
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [
        (block.split("\n")[0][7:], json.loads(block.split("\n")[1][6:]))
        for block in response.text.strip().split("\n\n")
    ]
    names = [n for n, _ in events]
    assert names[0] == "accepted" and names[-1] == "done"
    assert names.count("token") > 3
    assert [d["step"] for n, d in events if n == "status"][:2] == ["classify_intent", "retrieve_knowledge"]
    final = next(d for n, d in events if n == "message")
    assert final["citations"]


def test_handoff_creates_one_ticket_and_staff_can_reply(chat, make_api, db):
    assert "reference is TCK-1004" in chat("I want to talk to a human")["content"]
    agent = make_api("agent")
    assert agent.get("/conversations?status=HANDOFF").json()["total"] == 1
    assert chat.api.post(f"/conversations/{chat.id}/handoff", json={}).status_code == 200
    assert len(db.scalars(select(Ticket).where(Ticket.escalated)).all()) == 1
    # While handed off the assistant stays quiet.
    sent = chat.api.post(f"/conversations/{chat.id}/messages", json={"content": "Where is ORD-1001?"}).json()
    assert sent["reply"] is None
    staff = agent.post(f"/conversations/{chat.id}/messages", json={"content": "Hi, Arjun here."})
    assert staff.json()["user_message"]["role"] == "AGENT"
    assert agent.patch(f"/conversations/{chat.id}", json={"status": "ACTIVE"}).status_code == 200
    assert agent.post(f"/conversations/{chat.id}/messages", json={"content": "x"}).status_code == 403
    assert "ORD-1001" in chat("Where is ORD-1001?")["content"]


def test_logs_and_events_hold_no_message_text(chat, db):
    chat("Open a ticket: my card ending 4242 was charged twice")
    for event in db.scalars(select(AgentEvent)):
        assert "4242" not in json.dumps(event.data)
