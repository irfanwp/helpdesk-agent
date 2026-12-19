import pytest
from fastapi.testclient import TestClient

from helpdesk_agent.api import create_app
from helpdesk_agent.guards import RateLimiter


@pytest.fixture
def client(make_agent) -> TestClient:
    return TestClient(create_app(make_agent()))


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
