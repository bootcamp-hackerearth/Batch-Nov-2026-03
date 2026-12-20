import pytest
from coding.routing.confidence import check_confidence, route_suggestion
from coding.routing.exceptions import InvalidConfidenceError


@pytest.mark.parametrize(
    "confidence, expected",
    [
        (0.95, "pending"),
        (0.65, "queried"),
        (0.80, "pending"),
        (0.79, "queried"),
        (0.0, "queried"),
        (1.0, "pending"),
    ],
)
def test_confidence(confidence, expected):
    assert check_confidence(confidence) == expected


@pytest.mark.parametrize("confidence", [1.5, -0.5])
def test_invalid_confidence(confidence):
    with pytest.raises(InvalidConfidenceError):
        check_confidence(confidence)


def test_query_creation():
    status, query = route_suggestion("ENC001", 0.65, "J18.9", "J40")

    assert status == "queried"
    assert query is not None
    assert query.status == "open"


def test_no_query():
    status, query = route_suggestion("ENC001", 0.95, "J18.9", "J40")

    assert status == "pending"
    assert query is None
