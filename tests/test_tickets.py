from helpdesk_agent.tickets import TicketStore


def test_create_list_and_resolve(tickets: TicketStore) -> None:
    first = tickets.create(session_id="s", question="q1", summary="s1", reason="r", email=None)
    second = tickets.create(
        session_id="s", question="q2", summary="s2", reason="r", email="a@b.example"
    )
    assert (first.id, first.status) == (1, "open")
    assert [t.id for t in tickets.list()] == [second.id, first.id]

    resolved = tickets.resolve(first.id)
    assert resolved is not None and resolved.status == "resolved" and resolved.resolved_at
    assert [t.id for t in tickets.list(status="open")] == [second.id]
    assert tickets.resolve(999) is None


def test_tickets_persist_in_a_file(tmp_path) -> None:
    path = tmp_path / "t.db"
    store = TicketStore(path)
    store.create(session_id="s", question="q", summary="s", reason="r", email=None)
    store.close()
    reopened = TicketStore(path)
    assert len(reopened.list()) == 1
    reopened.close()


def test_set_email_only_fills_a_missing_email_on_an_open_ticket(tickets: TicketStore) -> None:
    ticket = tickets.create(session_id="s", question="q", summary="s", reason="r", email=None)
    updated = tickets.set_email(ticket.id, "a@b.example")
    assert updated is not None and updated.email == "a@b.example"
    assert tickets.set_email(ticket.id, "c@d.example") is None  # already has one
    other = tickets.create(session_id="s", question="q", summary="s", reason="r", email=None)
    tickets.resolve(other.id)
    assert tickets.set_email(other.id, "a@b.example") is None  # already resolved
    assert tickets.set_email(999, "a@b.example") is None
