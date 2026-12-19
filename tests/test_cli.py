from helpdesk_agent.cli import main
from tests.conftest import KB


def test_ask_answers(capsys, tmp_path) -> None:
    code = main(
        ["ask", "When will I get my refund?", "--kb", str(KB), "--db", str(tmp_path / "t.db")]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert "source: Refunds (refunds)" in out


def test_ask_hands_off(capsys, tmp_path) -> None:
    db = str(tmp_path / "t.db")
    code = main(["ask", "Who is your CEO?", "--kb", str(KB), "--db", db, "--email", "a@b.example"])
    out = capsys.readouterr().out
    assert code == 0
    assert "ticket #1" in out and "We'll reply to a@b.example" in out
