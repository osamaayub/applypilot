from app.domain.filters import location_ok, quick_score, role_ok, select
from app.domain.models import Preferences
from tests.conftest import job

P = Preferences()


def test_locations():
    assert location_ok(job(location="Islamabad, Pakistan", remote=False), P)
    assert location_ok(job(location="Rawalpindi", remote=False), P)
    assert not location_ok(job(location="Lahore, Pakistan", remote=False), P) is False  # Pakistan on-site counts
    assert location_ok(job(location="Worldwide"), P)
    assert location_ok(job(location="Anywhere in the World"), P)
    assert location_ok(job(location="APAC"), P)
    assert not location_ok(job(location="USA Only"), P)
    assert not location_ok(job(location="Europe"), P)
    assert not location_ok(job(location="Berlin, Germany", remote=False), P)
    assert not location_ok(job(location="Remote", description="Must be based in the United States. React role."), P)
    assert location_ok(job(location="Remote", description="Open worldwide, US or anywhere. React role."), P)


def test_roles():
    assert role_ok(job(title="Senior Full Stack Engineer (React/Node)"), P)
    assert role_ok(job(title="Frontend Developer"), P)
    assert not role_ok(job(title="Principal Engineer, Platform"), P)
    assert not role_ok(job(title="Account Executive"), P)
    assert not role_ok(job(title="Full Stack Engineer", description="Requires 10+ years of experience."), P)


def test_quick_score_prefers_my_stack(resume):
    mine = quick_score(job(title="React Developer", description="React, Next.js, Node.js, PostgreSQL"), resume)
    other = quick_score(job(title="Software Engineer", description="Java, Spring, Kubernetes, Kafka, Scala"), resume)
    assert mine > 80 and other < 20


def test_select_dedupes_and_sorts(resume):
    js = [job(id="a", title="React Developer", description="React Node.js"), job(id="a", title="React Developer"),
          job(id="b", title="React Developer"), job(id="c", title="Full Stack Engineer", description="Java Spring", company="Other"),
          job(id="d", title="Full Stack Engineer", location="USA only", company="Third")]
    out = select(js, P, resume)
    assert [j.id for j in out] == ["a", "c"]
