import pytest
from datetime import datetime, timedelta
from coding.routing.queries import Query


@pytest.fixture
def query():
    return Query("ENC001", "Confirm diagnosis", ["J18.9", "J40"])


def test_query_creation(query):
    assert query.status == "open"
    assert query.response is None
    assert query.query_id
    assert query.enc_id == "ENC001"


def test_query_options(query):
    assert query.options == [
        "J18.9", "J40", "other", "clinically undetermined"
    ]


def test_invalid_options():
    with pytest.raises(ValueError):
        Query("ENC001", "Confirm diagnosis", ["J18.9"])


def test_deadline(query):
    assert query.due_at - query.created_at == timedelta(hours=48)


def test_answer(query):
    query.answer("J18.9")

    assert query.response == "J18.9"
    assert query.status == "answered"


def test_invalid_answer(query):
    with pytest.raises(ValueError):
        query.answer("Invalid")


def test_escalation(query, capsys):
    query.due_at = datetime.now() - timedelta(hours=1)

    assert query.escalate() is True
    assert query.status == "escalated"
    assert "Physician advisor notified" in capsys.readouterr().out


def test_no_escalation(query):
    assert query.escalate() is False
    assert query.status == "open"


def test_close(query):
    query.answer("J18.9")
    query.close()

    assert query.status == "closed"


def test_invalid_close(query):
    with pytest.raises(ValueError):
        query.close()