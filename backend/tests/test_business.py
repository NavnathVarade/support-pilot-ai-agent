import pytest


def _first(api, path):
    return api.get(path).json()["items"][0]


def test_customers_only_see_their_own_orders(make_api):
    priya, sam = make_api("priya"), make_api("sam")
    mine = priya.get("/orders").json()
    assert mine["total"] == 4
    other = _first(sam, "/orders")
    assert priya.get(f"/orders/{other['id']}").status_code == 404
    assert priya.get(f"/orders?customer_id={other['customer_id']}").json()["total"] == 4


def test_tenants_are_isolated(make_api):
    acme_admin, globex_admin = make_api("admin"), make_api("globex_admin")
    acme_ticket = _first(acme_admin, "/tickets")
    acme_customer = _first(acme_admin, "/customers")
    assert globex_admin.get(f"/tickets/{acme_ticket['id']}").status_code == 404
    assert globex_admin.get(f"/customers/{acme_customer['id']}").status_code == 404
    assert globex_admin.get("/tickets").json()["total"] == 0
    assert globex_admin.get("/knowledge/documents").json()["total"] == 0
    response = globex_admin.post(
        "/tickets", json={"subject": "x", "description": "y", "customer_id": acme_customer["id"]}
    )
    assert response.status_code == 404


def test_customer_cannot_open_a_ticket_for_someone_else(make_api):
    priya, sam = make_api("priya"), make_api("sam")
    sam_id = _first(sam, "/orders")["customer_id"]
    created = priya.post("/tickets", json={"subject": "Help", "description": "Please", "customer_id": sam_id})
    assert created.status_code == 201
    assert created.json()["customer_name"] == "Priya Sharma"
    assert sam.get(f"/tickets/{created.json()['id']}").status_code == 404


def test_ticket_creation_is_idempotent_per_key(make_api):
    priya = make_api("priya")
    body = {"subject": "Broken hinge", "description": "It snapped."}
    first = priya.post("/tickets", json=body, headers={"Idempotency-Key": "abc"}).json()
    second = priya.post("/tickets", json=body, headers={"Idempotency-Key": "abc"}).json()
    assert first["id"] == second["id"]
    assert priya.get("/tickets").json()["total"] == 3


def test_assignment_status_updates_and_internal_notes(make_api):
    agent, priya = make_api("agent"), make_api("priya")
    ticket = priya.post("/tickets", json={"subject": "Late", "description": "Where?"}).json()
    me = agent.get("/auth/me").json()
    updated = agent.patch(f"/tickets/{ticket['id']}", json={"assignee_id": me["id"], "status": "IN_PROGRESS"})
    assert updated.status_code == 200 and updated.json()["assignee_name"] == "Arjun Agent"
    assert agent.get("/tickets?assigned=me").json()["total"] >= 1
    assert agent.post(f"/tickets/{ticket['id']}/notes", json={"body": "Checked courier"}).status_code == 201
    assert len(agent.get(f"/tickets/{ticket['id']}").json()["notes"]) == 1
    assert priya.get(f"/tickets/{ticket['id']}").json()["notes"] == []
    assert priya.post(f"/tickets/{ticket['id']}/notes", json={"body": "x"}).status_code == 403
    assert priya.patch(f"/tickets/{ticket['id']}", json={"status": "RESOLVED"}).status_code == 403
    assert priya.patch(f"/tickets/{ticket['id']}", json={"status": "CLOSED"}).status_code == 200
    assert agent.patch(f"/tickets/{ticket['id']}", json={"status": "IN_PROGRESS"}).status_code == 422


def test_tickets_cannot_be_assigned_to_customers(make_api):
    agent, priya = make_api("agent"), make_api("priya")
    ticket = _first(agent, "/tickets")
    customer_user = priya.get("/auth/me").json()["id"]
    assert agent.patch(f"/tickets/{ticket['id']}", json={"assignee_id": customer_user}).status_code == 422


def test_filtering_search_sorting_and_pagination(make_api):
    agent = make_api("agent")
    assert agent.get("/tickets?status=RESOLVED").json()["total"] == 1
    assert agent.get("/tickets?q=pairing").json()["total"] == 1
    assert agent.get("/tickets?q=%25").json()["total"] == 0  # wildcard is escaped
    page = agent.get("/tickets?page_size=2&sort=number").json()
    assert [t["number"] for t in page["items"]] == ["TCK-1001", "TCK-1002"] and page["total"] == 3
    assert agent.get("/tickets?sort=description").status_code == 422
    assert agent.get("/tickets?page_size=1000").status_code == 422


@pytest.mark.parametrize("payload", ["'; DROP TABLE tickets;--", "1' OR '1'='1"])
def test_search_is_not_injectable(make_api, payload):
    agent = make_api("agent")
    assert agent.get("/tickets", params={"q": payload}).json()["total"] == 0
    assert agent.get("/tickets").json()["total"] == 3


def test_conversations_persist_and_are_private(make_api):
    priya, sam = make_api("priya"), make_api("sam")
    conversation = priya.conversation()
    priya.say(conversation, "Where is ORD-1001?")
    messages = priya.get(f"/conversations/{conversation}/messages").json()
    assert [m["role"] for m in messages] == ["CUSTOMER", "ASSISTANT"]
    assert priya.get("/conversations").json()["items"][0]["title"] == "Where is ORD-1001?"
    assert sam.get(f"/conversations/{conversation}").status_code == 404
    assert sam.get(f"/conversations/{conversation}/messages").status_code == 404
    assert sam.post(f"/conversations/{conversation}/messages", json={"content": "hi"}).status_code == 404


def test_staff_cannot_start_customer_conversations(make_api):
    assert make_api("admin").post("/conversations", json={}).status_code == 403


def test_profile_update(make_api):
    priya = make_api("priya")
    updated = priya.patch("/auth/me", json={"full_name": "Priya S", "phone": "+91 11111 22222"})
    assert updated.json()["phone"] == "+91 11111 22222"
    assert updated.json()["company"] == "Sharma Studios"
