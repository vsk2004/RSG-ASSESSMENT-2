"""API tests: valid audit end to end (fake site), and clear errors for bad input."""
import pytest
from fastapi.testclient import TestClient

from app import audit_service, main
from app.url_validation import validate_url
from tests.conftest import public_resolver, site_handler

import httpx


@pytest.fixture
def client(tmp_db, monkeypatch):
    monkeypatch.setattr(main, "validate_url", lambda u: validate_url(u, resolver=public_resolver))
    real = audit_service.make_fetcher
    monkeypatch.setattr(audit_service, "make_fetcher",
                        lambda resolver=None, transport=None: real(public_resolver, httpx.MockTransport(site_handler)))
    with TestClient(main.app) as c:
        yield c


def test_missing_url_returns_422(client):
    r = client.post("/api/audit", json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "missing_url"


@pytest.mark.parametrize("url, code", [("not a url", "invalid_url"), ("ftp://acme.test", "unsupported_scheme"),
                                       ("http://127.0.0.1", "blocked_host")])
def test_invalid_url_returns_400(client, url, code):
    r = client.post("/api/audit", json={"url": url})
    assert r.status_code == 400 and r.json()["error"]["code"] == code


def test_valid_audit_returns_structured_json(client):
    r = client.post("/api/audit", json={"url": "https://acme.test", "use_ai": True})
    assert r.status_code == 200
    data = r.json()
    assert [m["key"] for m in data["metrics"]] == ["titles_meta", "broken_links", "performance", "image_alt", "headings"]
    assert 0 <= data["score"]["overall"] <= 100
    assert data["pages_crawled"] == 3
    assert any(i["type"] == "broken_link" for i in data["issues"])
    assert all(i["evidence"] and i["severity"] in ("critical", "high", "medium", "low") for i in data["issues"])
    assert data["projection"]["projected"]["overall"] >= data["score"]["overall"]
    assert data["action_plan"] and data["ai"]["configured"] is False  # LLM off in tests -> rule-based
    # stored in history and retrievable
    hist = client.get("/api/audits").json()["audits"]
    assert hist[0]["id"] == data["id"] and hist[0]["status"] == "completed"
    proj = client.post(f"/api/audits/{data['id']}/projection", json={"issue_ids": []}).json()
    assert proj["improvement"] == 0


def test_unknown_audit_returns_404(client):
    r = client.get("/api/audits/doesnotexist")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
