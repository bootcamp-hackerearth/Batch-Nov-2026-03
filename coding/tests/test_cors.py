import pytest

from coding import create_app


@pytest.fixture
def client():

    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "CORS_ALLOWED_ORIGINS": [
            "http://localhost:5001",
            "http://127.0.0.1:5001"
        ]
    })

    return app.test_client()


@pytest.mark.parametrize("origin", [
    "http://localhost:5001",
    "http://127.0.0.1:5001"
])
def test_allowed_origin(client, origin):

    response = client.get(
        "/api/v1/health",
        headers={"Origin": origin}
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin


def test_disallowed_origin(client):

    response = client.get(
        "/api/v1/health",
        headers={"Origin": "https://untrusted.example"}
    )

    assert "Access-Control-Allow-Origin" not in response.headers


def test_cors_preflight(client):

    response = client.options(
        "/api/v1/encounters",
        headers={
            "Origin": "http://localhost:5001",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type"
        }
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5001"
    assert "POST" in response.headers["Access-Control-Allow-Methods"]
    assert "content-type" in response.headers[
        "Access-Control-Allow-Headers"
    ].lower()


def test_cors_on_validation_error(client):

    response = client.get(
        "/api/v1/worklist?status=invalid",
        headers={"Origin": "http://localhost:5001"}
    )

    assert response.status_code == 422
    assert response.is_json
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5001"


def test_request_without_origin(client):

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert "Access-Control-Allow-Origin" not in response.headers
