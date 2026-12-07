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
