"""POST /api/billing/spend-credits input bounds (columns are String(100)/String(255); Postgres enforces them)."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(supabase_auth):
    from main import app

    return TestClient(app), supabase_auth.headers("user_spend", "spend@example.com")


def _spend(client, headers, **body):
    base = {"amount": 1, "action": "qa_action"}
    base.update(body)
    return client.post("/api/billing/spend-credits", headers=headers, json=base)


def test_valid_spend_still_works(client):
    c, h = client
    res = _spend(c, h, reference_id="job-1", notes="ok")
    assert res.status_code == 200
    assert res.json()["deducted"] == 1


@pytest.mark.parametrize("body", [
    {"action": "x" * 101},           # > String(100)
    {"action": ""},                  # empty
    {"reference_id": "r" * 256},     # > String(255)
    {"notes": "n" * 1001},           # unbounded Text -> capped
    {"amount": 0},
    {"amount": -5},
    {"amount": 100_001},
    {"amount": 2 ** 70},
])
def test_out_of_bounds_input_is_422_not_500(client, body):
    c, h = client
    res = _spend(c, h, **body)
    assert res.status_code == 422, (body, res.status_code)
    assert res.json()["error"]["code"]


def test_boundary_values_are_accepted(client):
    c, h = client
    assert _spend(c, h, action="a" * 100, reference_id="r" * 255, notes="n" * 1000).status_code == 200


def test_requires_auth(client):
    c, _ = client
    assert c.post("/api/billing/spend-credits", json={"amount": 1, "action": "x"}).status_code == 401
