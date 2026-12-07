import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import job


class Deny:
    def __call__(self, token):
        from app.core.security import Unauthorized

        if token != "good":
            raise Unauthorized("no")


@pytest.fixture
def client(agent):
    app.state.agent = agent
    app.state.auth = Deny()
    app.state.cron_secret = "cron-test"
    c = TestClient(app)
    r = c.post("/api/auth/signup", headers=APP, json={"email": "Owner@Example.com", "password": "correct horse battery"})
    assert r.status_code == 201
    H["X-Session-Token"] = r.json()["token"]
    yield c
    for k in ("agent", "auth", "cron_secret"):
        if hasattr(app.state, k):
            delattr(app.state, k)


APP = {"Authorization": "Bearer good"}  # the frontend's OIDC token only
H = dict(APP)  # plus the owner's session, filled in by the fixture


def test_health_is_public(client):
    assert client.get("/api/health").status_code == 200


def test_everything_else_needs_the_frontend_token(client):
    for method, path in [("get", "/api/profile"), ("get", "/api/jobs"), ("post", "/api/jobs/refresh"), ("post", "/api/jobs/j1/apply")]:
        assert getattr(client, method)(path).status_code == 401
        assert getattr(client, method)(path, headers={"Authorization": "Bearer forged"}).status_code == 401


def test_cron_needs_its_secret(client):
    assert client.get("/api/cron/refresh").status_code == 401
    assert client.get("/api/cron/refresh", headers=H).status_code == 401  # the frontend token and session are not enough
    assert client.get("/api/cron/refresh", headers={"Authorization": "Bearer cron-test"}).status_code == 200


def test_full_flow(client, agent):
    agent.store.upsert_jobs([job()])
    assert client.get("/api/jobs", headers=H).json()[0]["has_email"] is True
    r = client.post("/api/jobs/j1/prepare", headers=H)
    assert r.status_code == 200 and r.json()["score"] == 75
    r = client.put("/api/jobs/j1/letter", headers=H, json={"cover_letter": "Dear team, I built React apps at SensViz and led 77 people. " * 2})
    assert r.status_code == 200 and r.json()["tailored"]["notes"]  # the edit is checked too
    pdf = client.get("/api/jobs/j1/resume.pdf", headers=H)
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content[:4] == b"%PDF"
    assert client.post("/api/jobs/j1/apply", headers=H).json()["status"] == "applied"
    assert client.get("/api/status", headers=H).json()["applied_today"] == 1
    assert client.post("/api/jobs/nope/prepare", headers=H).status_code == 404


def test_profile_roundtrip(client):
    p = client.get("/api/profile", headers=H).json()
    p["preferences"]["autopilot"] = True
    assert client.put("/api/profile", headers=H, json=p).json()["preferences"]["autopilot"] is True
    p["preferences"]["daily_apply_cap"] = 999
    assert client.put("/api/profile", headers=H, json=p).status_code == 422


def test_health_works_without_ai_key_and_ai_routes_explain(client, agent):
    agent.chains = None
    h = client.get("/api/health").json()
    assert h["status"] == "ok" and "ai" in h and "email" in h  # flags only, never values
    agent.store.upsert_jobs([job()])
    r = client.post("/api/jobs/j1/prepare", headers=H)
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["detail"]


def test_every_route_is_protected(client):
    """Guard against a new route being added without auth: everything but health and cron needs the token."""
    from app.main import app as fastapi_app

    for route in fastapi_app.routes:
        path = getattr(route, "path", "")
        if not path.startswith("/api/") or path in ("/api/health",) or path.startswith("/api/cron/"):
            continue
        for method in getattr(route, "methods", []) - {"HEAD", "OPTIONS"}:
            url = path.replace("{job_id}", "j1")
            assert client.request(method, url).status_code == 401, f"{method} {path} is not protected"


def test_data_routes_need_a_session_too(client):
    assert client.get("/api/jobs", headers=APP).status_code == 401
    assert client.get("/api/jobs", headers=APP | {"X-Session-Token": "made-up"}).status_code == 401
    assert client.get("/api/jobs", headers=H).status_code == 200


def test_signup_only_once(client):
    assert client.get("/api/auth/status", headers=APP).json() == {"signup_open": False}
    r = client.post("/api/auth/signup", headers=APP, json={"email": "intruder@example.com", "password": "another long password"})
    assert r.status_code == 403


def test_login_logout_and_me(client):
    bad = client.post("/api/auth/login", headers=APP, json={"email": "owner@example.com", "password": "wrong password"})
    assert bad.status_code == 401 and bad.json()["detail"] == "Wrong email or password."
    unknown = client.post("/api/auth/login", headers=APP, json={"email": "nobody@example.com", "password": "x"})
    assert unknown.json()["detail"] == "Wrong email or password."  # same answer: no hint which emails exist
    r = client.post("/api/auth/login", headers=APP, json={"email": " OWNER@example.com ", "password": "correct horse battery"})
    assert r.status_code == 200
    tok = {"X-Session-Token": r.json()["token"]}
    assert client.get("/api/auth/me", headers=APP | tok).json() == {"email": "owner@example.com"}
    client.post("/api/auth/logout", headers=APP | tok)
    assert client.get("/api/auth/me", headers=APP | tok).status_code == 401


def test_lockout_after_five_wrong_passwords(client):
    for _ in range(5):
        client.post("/api/auth/login", headers=APP, json={"email": "owner@example.com", "password": "nope nope"})
    r = client.post("/api/auth/login", headers=APP, json={"email": "owner@example.com", "password": "correct horse battery"})
    assert r.status_code == 429


def test_auth_routes_still_need_the_frontend_token(client):
    assert client.get("/api/auth/status").status_code == 401
    assert client.post("/api/auth/login", json={"email": "owner@example.com", "password": "correct horse battery"}).status_code == 401
