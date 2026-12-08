import threading

import pytest

from app.services.agent import AgentError
from tests.conftest import fake_chains, job


def test_prepare_scores_checks_and_stores(agent):
    agent.store.upsert_jobs([job()])
    app = agent.prepare("j1")
    graphql = [r for r in app.requirements if r.skill == "GraphQL"][0]
    assert not graphql.verified and graphql.verdict == "no"  # invented quote rejected
    assert app.score == round(100 * 6 / 8) and app.capped is False  # 2 musts yes, 2 nice no
    t = {b.id: b for b in app.tailored.bullets}
    assert not t["e0.0"].kept_original  # honest rewording kept
    assert t["e0.1"].kept_original and "GraphQL" not in t["e0.1"].text  # added tech reverted
    assert t["e0.2"].kept_original and "9,999" not in t["e0.2"].text  # changed number reverted
    assert "12 engineers" not in app.cover_letter and "Kubernetes clusters" not in app.cover_letter
    assert app.cover_letter.startswith("Dear Hiring Team at Acme,") and "alex.morgan@example.com" in app.cover_letter
    assert agent.store.get_job("j1").status == "prepared"
    # skills: same items, new order, nothing added or lost
    assert [sorted(g.items) for g in app.tailored.skills] == [sorted(g.items) for g in agent.profile().resume.skills]


def test_headline_with_new_tech_is_reverted(agent, resume):
    agent.chains = fake_chains(resume, headline="Senior Kubernetes Engineer")
    agent.store.upsert_jobs([job()])
    app = agent.prepare("j1")
    assert app.tailored.headline == resume.headline


def test_missing_bullets_are_kept(agent, resume):
    from app.infra.llm import BulletOut

    agent.chains = fake_chains(resume, bullets_override=[BulletOut(id="e1.2", text="Cut bundle size by 25% with code splitting, raising Lighthouse scores by 18 points.")])
    agent.store.upsert_jobs([job()])
    app = agent.prepare("j1")
    assert len(app.tailored.bullets) == len(resume.bullets())


def test_apply_sends_once(agent):
    agent.store.upsert_jobs([job()])
    agent.prepare("j1")
    a = agent.apply("j1")
    assert a.status == "applied" and a.channel == "email" and len(agent.sent) == 1
    msg = agent.sent[0]
    assert msg["To"] == "jobs@acme.example" and "Full-Stack Engineer" in msg["Subject"]
    assert msg["From"].startswith("Alex Morgan <")  # sender name comes from the resume
    att = [p for p in msg.iter_attachments()][0]
    assert att.get_filename() == "Alex_Morgan_Resume.pdf" and att.get_content()[:4] == b"%PDF"
    assert agent.apply("j1").status == "applied" and len(agent.sent) == 1  # second call is a no-op


def test_parallel_apply_sends_once(agent):
    agent.store.upsert_jobs([job()])
    agent.prepare("j1")
    errors = []

    def go():
        try:
            agent.apply("j1")
        except AgentError as e:
            errors.append(str(e))

    ts = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(agent.sent) == 1


def test_no_email_posting_cannot_be_auto_applied(agent):
    agent.store.upsert_jobs([job(apply_email="")])
    agent.prepare("j1")
    with pytest.raises(AgentError, match="no application email"):
        agent.apply("j1")


def test_email_not_configured(agent):
    agent.s = agent.s.model_copy(update={"smtp_password": None})
    agent.store.upsert_jobs([job()])
    agent.prepare("j1")
    with pytest.raises(AgentError, match="email sending is off"):
        agent.apply("j1")
    assert agent.sent == []


def test_send_failure_is_recorded(agent):
    def boom(s, m):
        raise OSError("smtp down")

    agent.send = boom
    agent.store.upsert_jobs([job()])
    agent.prepare("j1")
    with pytest.raises(AgentError):
        agent.apply("j1")
    assert agent.store.get_application("j1").status == "failed"


def test_daily_apply_respects_autopilot_score_and_cap(agent):
    agent.store.upsert_jobs([job(id=f"j{i}", company=f"C{i}") for i in range(6)])
    for i in range(6):
        agent.prepare(f"j{i}")
    assert agent.daily_apply()["reason"] == "autopilot is off" and agent.sent == []
    p = agent.profile()
    p.preferences.autopilot, p.preferences.daily_apply_cap, p.preferences.min_score_to_apply = True, 2, 60
    agent.store.save_profile(p)
    assert agent.daily_apply()["sent"] == 2 and len(agent.sent) == 2
    assert agent.daily_apply()["sent"] == 0  # cap reached for today
    p.preferences.min_score_to_apply = 90
    p.preferences.daily_apply_cap = 10
    agent.store.save_profile(p)
    assert agent.daily_apply()["sent"] == 0  # score 75 is below 90


def test_daily_prepare_skips_low_quick_scores(agent):
    agent.store.upsert_jobs([job(id="hi", quick_score=80), job(id="lo", quick_score=10, company="Z")])
    out = agent.daily_prepare()
    assert out["prepared"] == 1 and agent.store.get_job("lo").status == "new"


def test_refresh_stores_every_job_and_marks_the_misfits(agent):
    agent.fetch = lambda prefs: ([job(id="ok"), job(id="us", location="USA only", company="B"), job(id="role", title="Sales Manager", company="C")], {"Test": "3 jobs"})
    out = agent.refresh()
    assert out["found"] == 3 and out["kept"] == 1 and out["new"] == 1 and out["filtered_saved"] == 2
    assert [j.id for j in agent.store.list_jobs(status="new")] == ["ok"]
    assert {j.id for j in agent.store.list_jobs(status="filtered")} == {"us", "role"}
    again = agent.refresh()
    assert again["new"] == 0 and again["filtered_saved"] == 0


def test_import_and_pdf(agent):
    j = agent.import_job("React Developer", "Pasted Co", "https://linkedin.com/jobs/1", "Islamabad", "", "Build React and Next.js apps with Node.js. " * 3)
    assert j.source == "Imported" and j.quick_score > 50
    assert agent.resume_pdf(None)[:4] == b"%PDF"
    agent.prepare(j.id)
    assert agent.resume_pdf(j.id)[:4] == b"%PDF"


def test_refresh_clears_an_email_that_was_wrongly_detected(agent):
    agent.store.upsert_jobs([job(id="gp", apply_email="careers@g-p.com")])
    agent.fetch = lambda prefs: ([job(id="gp", apply_email="")], {"Test": "1 job"})
    assert agent.refresh()["emails_rechecked"] == 1
    assert agent.store.get_job("gp").apply_email == ""
