"""Test khoi dong app - chua can DB."""

from fastapi.testclient import TestClient

from app.main import app


def test_root():
    with TestClient(app) as client:
        res = client.get("/")
    assert res.status_code == 200
    assert res.json()["service"] == "product-advisor-agent"
