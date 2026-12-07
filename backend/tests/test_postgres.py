"""Same behaviour on real Postgres. Runs when TEST_DATABASE_URL is set (CI and local); skipped otherwise.
Never point this at production: it empties the tables."""

import os
import threading

import pytest

from app.services.agent import Agent, AgentError
from app.domain.models import Profile
from tests.conftest import Sent, fake_chains, job

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


@pytest.fixture
def pg_agent(resume, settings):
    from app.infra.store import PgStore

    store = PgStore(URL)
    store._q("TRUNCATE applications, jobs, events, profile")
    store.save_profile(Profile(resume=resume))
    a = Agent(store=store, chains=fake_chains(resume), settings=settings, fetch=lambda p: ([], {}), send=Sent())
    a.sent = a.send
    return a


def test_profile_jobs_and_application_roundtrip(pg_agent):
    s = pg_agent.store
    assert s.upsert_jobs([job(), job()]) == 1
    app = pg_agent.prepare("j1")
    assert s.get_job("j1").status == "prepared"
    assert s.get_application("j1").score == app.score
    assert s.get_profile().resume.name == "Alex Morgan"
    assert [j.id for j in s.list_jobs("prepared")] == ["j1"]


def test_concurrent_apply_sends_exactly_once(pg_agent):
    pg_agent.store.upsert_jobs([job()])
    pg_agent.prepare("j1")
    errs = []

    def go():
        try:
            pg_agent.apply("j1")
        except AgentError as e:
            errs.append(e)

    ts = [threading.Thread(target=go) for _ in range(10)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(pg_agent.sent) == 1
    assert pg_agent.store.applied_today() == 1
    assert pg_agent.store.get_application("j1").status == "applied"


def test_events(pg_agent):
    pg_agent.store.log("test", "hello")
    assert pg_agent.store.events(5)[0]["message"] == "hello"


def test_only_one_owner_and_sessions(pg_agent):
    from app.domain.auth import token_hash
    from app.services.auth import Auth, AuthError

    store = pg_agent.store
    store._q("TRUNCATE users CASCADE")
    auth = Auth(store)
    s = auth.signup("me@example.com", "a long password")
    assert store.create_owner("other@example.com", "x") is None  # the database refuses a second account
    try:
        auth.signup("other@example.com", "a long password")
    except AuthError as e:
        assert e.status == 403
    assert auth.me(s.token)["email"] == "me@example.com"
    assert store._q("SELECT count(*) FROM sessions WHERE token_hash = %s", (token_hash(s.token),), "one")[0] == 1
    auth.logout(s.token)
    assert auth.me(s.token) is None


def test_filtered_jobs_are_saved_and_pruned(pg_agent):
    from tests.conftest import job

    store = pg_agent.store
    store._q("DELETE FROM jobs")
    store.upsert_jobs([job(id="f1", status="filtered")])
    assert store.get_job("f1").status == "filtered"
    store._q("UPDATE jobs SET created_at = now() - interval '40 days' WHERE id = 'f1'")
    assert store.prune_filtered() == 1 and store.get_job("f1") is None
