import pytest
from fastapi.testclient import TestClient

from helpdesk_agent.api import create_app
from helpdesk_agent.guards import RateLimiter


@pytest.fixture
def client(make_agent) -> TestClient:
    return TestClient(create_app(make_agent(), staff_password=""))


def test_pages_are_served(client: TestClient) -> None:
    assert "Help assistant" in client.get("/").text
    assert "Handoff tickets" in client.get("/tickets").text
    assert client.get("/healthz").json() == {"status": "ok", "llm": "fake"}


def test_chat_answers_with_sources(client: TestClient) -> None:
    res = client.post("/api/chat", json={"message": "Can I pay with Apple Pay?"})
    body = res.json()
    assert res.status_code == 200
    assert body["outcome"] == "answered"
    assert body["sources"] == [{"id": "payment-methods", "title": "Payment methods"}]
    assert body["session_id"]


def test_handoff_shows_up_in_tickets_and_can_be_resolved(client: TestClient) -> None:
    res = client.post(
        "/api/chat",
        json={
            "message": "Do you offer wholesale prices?",
            "session_id": "abc",
            "email": "a@b.example",
        },
    )
    body = res.json()
    assert body["outcome"] == "handed_off" and body["ticket_id"] == 1

    tickets = client.get("/api/tickets?status=open").json()
    assert [(t["id"], t["email"], t["session_id"]) for t in tickets] == [(1, "a@b.example", "abc")]

    assert client.post("/api/tickets/1/resolve").json()["status"] == "resolved"
    assert client.get("/api/tickets?status=open").json() == []
    assert client.post("/api/tickets/99/resolve").status_code == 404


def test_bad_input_is_rejected(client: TestClient) -> None:
    assert client.post("/api/chat", json={"message": "x" * 1500}).status_code == 422
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "email": "nope"}).status_code == 422
    assert client.post("/api/chat", json={"message": "hi", "session_id": "../x"}).status_code == 422
    assert client.get("/api/tickets?status=weird").status_code == 422


def test_rate_limit(make_agent) -> None:
    client = TestClient(create_app(make_agent(rate_limiter=RateLimiter(limit=1))))
    payload = {"message": "Can I pay with Apple Pay?", "session_id": "s"}
    assert client.post("/api/chat", json=payload).status_code == 200
    res = client.post("/api/chat", json=payload)
    assert res.status_code == 429
    assert "too quickly" in res.json()["detail"]


def test_rate_limit_per_ip_address_covers_new_chats(make_agent) -> None:
    client = TestClient(create_app(make_agent(), ip_limiter=RateLimiter(limit=2)))
    for _ in range(2):  # no session_id: each message starts a new chat
        assert client.post("/api/chat", json={"message": "Apple Pay?"}).status_code == 200
    assert client.post("/api/chat", json={"message": "Apple Pay?"}).status_code == 429


def test_email_only_message_is_noted(client: TestClient) -> None:
    payload = {"message": "Do you offer wholesale prices?", "session_id": "s"}
    ticket_id = client.post("/api/chat", json=payload).json()["ticket_id"]
    body = client.post("/api/chat", json={"message": "a@b.example", "session_id": "s"}).json()
    assert (body["outcome"], body["ticket_id"]) == ("noted", ticket_id)
    assert client.get("/api/tickets").json()[0]["email"] == "a@b.example"


def test_staff_password_protects_tickets_but_not_chat(make_agent) -> None:
    client = TestClient(create_app(make_agent(), staff_password="s3cret"))
    assert client.get("/").status_code == 200
    assert client.post("/api/chat", json={"message": "Apple Pay?"}).status_code == 200
    for method, url in [
        ("GET", "/tickets"),
        ("GET", "/api/tickets"),
        ("POST", "/api/tickets/1/resolve"),
    ]:
        res = client.request(method, url)
        assert res.status_code == 401 and "Basic" in res.headers["www-authenticate"]
        assert client.request(method, url, auth=("staff", "wrong")).status_code == 401
    assert client.get("/api/tickets", auth=("staff", "s3cret")).status_code == 200
    assert client.get("/tickets", auth=("anyone", "s3cret")).status_code == 200
