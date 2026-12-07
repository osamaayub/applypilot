import httpx

from app.domain.models import Profile, TargetCompany
from app.infra import careers
from tests.conftest import job


def test_employer_domain_skips_job_boards():
    assert careers.employer_domain("https://remotive.com/x", "https://boards.greenhouse.io/acme/1") == ""
    assert careers.employer_domain("https://www.acme.com/careers/42") == "acme.com"
    assert careers.employer_domain("https://jobs.acme.com.pk/a") == "acme.com.pk"


def test_pick_only_hiring_boxes_on_the_employers_domain():
    text = "sales@acme.com support@acme.com careers@other.io hr@acme.com mailto:careers@acme.com"
    assert careers.pick(text, "acme.com") == "careers@acme.com"
    assert careers.pick("info@acme.com", "acme.com") == ""


def test_find_hiring_email_reads_the_careers_page():
    def handler(req: httpx.Request):
        if req.url.path == "/careers":
            return httpx.Response(200, headers={"content-type": "text/html"}, text='<a href="mailto:jobs@acme.com?subject=CV">Email us</a>')
        return httpx.Response(404)
    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        assert careers.find_hiring_email(c, "acme.com") == "jobs@acme.com"


def test_good_match_without_email_gets_one_from_the_careers_page(agent):
    agent.lookup_email = lambda domain: "careers@acme.example" if domain == "acme.example" else ""
    agent.store.upsert_jobs([job(apply_email="", url="https://acme.example/jobs/1", apply_url="https://acme.example/jobs/1")])
    out = agent.daily_prepare()
    assert out["emails_found"] == 1
    j = agent.store.get_job("j1")
    assert j.apply_email == "careers@acme.example" and j.email_source == "careers page"


def _with_targets(agent, resume, n=3, **prefs):
    targets = [TargetCompany(name=f"Co{i}", email=f"hr@co{i}.pk", website=f"https://co{i}.pk") for i in range(n)]
    p = agent.profile().preferences.model_copy(update={"autopilot": True, "target_companies": targets, **prefs})
    agent.store.save_profile(Profile(resume=resume, preferences=p))
    agent.read_site = lambda url: "We build fintech apps in Islamabad with React and Node."


def test_open_applications_once_per_company_within_limits(agent, resume):
    _with_targets(agent, resume, n=3, open_applications_per_day=2)
    first = agent.daily_outreach()["open_applications"]
    assert first["sent"] == 2 and len(agent.sent) == 2 and first["not_contacted_yet"] == 1
    assert "open application" in agent.sent[0]["Subject"].lower()
    again = agent.daily_outreach()["open_applications"]
    assert again["sent"] == 0  # today's limit used
    assert {m["To"] for m in agent.sent} <= {"hr@co0.pk", "hr@co1.pk"}


def test_open_applications_need_autopilot(agent, resume):
    _with_targets(agent, resume, autopilot=False)
    assert agent.daily_outreach()["open_applications"]["reason"] == "autopilot is off"
    assert len(agent.sent) == 0


def test_open_applications_share_the_daily_cap(agent, resume):
    _with_targets(agent, resume, n=3, open_applications_per_day=3, daily_apply_cap=1)
    assert agent.daily_outreach()["open_applications"]["sent"] == 1


def test_queue_and_digest(agent):
    agent.store.upsert_jobs([job(id="q1", apply_email="", title="Frontend Dev", apply_url="https://linkedin.com/jobs/1"), job(id="e1")])
    agent.prepare("q1")
    agent.prepare("e1")
    q = agent.queue()
    assert [x["job"]["id"] for x in q] == ["q1"] and q[0]["cover_letter"]  # the email job is the agent's, not yours
    d = agent.daily_outreach()["digest"]
    assert d == {"sent": True, "jobs": 1}
    assert "linkedin.com/jobs/1" in agent.sent[-1].get_content() and agent.sent[-1]["To"] == "me@gmail.com"
    assert agent.daily_outreach()["digest"]["reason"] == "already sent today"
