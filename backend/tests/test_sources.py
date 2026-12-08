import json

import httpx

from app.infra import sources
from app.domain.models import Preferences

FEEDS = {
    "remoteok.com": json.dumps([{"legal": "x"}, {"id": 1, "position": "React Dev", "company": "R1", "location": "Worldwide", "tags": ["react"],
                                 "description": "&lt;p&gt;Build UIs. Send your CV to hire@r1.io&lt;/p&gt;", "url": "https://remoteok.com/1", "date": "2026-12-01T00:00:00Z"}]),
    "remotive.com": json.dumps({"jobs": [{"id": 2, "title": "Full Stack", "company_name": "R2", "candidate_required_location": "Pakistan",
                                          "description": "<ul><li>Node</li></ul>", "url": "https://remotive.com/2", "publication_date": "2026-12-01T10:00:00"}]}),
    "www.arbeitnow.com": json.dumps({"data": [{"slug": "s3", "title": "Frontend", "company_name": "R3", "remote": True, "location": "Berlin",
                                               "description": "<p>Vue</p>", "url": "https://arbeitnow.com/3", "created_at": 1764547200}]}),
    "weworkremotely.com": """<rss><channel><item><title>R4: Senior React Engineer</title><region>Anywhere in the World</region>
        <link>https://weworkremotely.com/4</link><description>&lt;p&gt;React&lt;/p&gt;</description><pubDate>Mon, 01 Dec 2026 10:00:00 +0000</pubDate></item></channel></rss>""",
    "boards-api.greenhouse.io": json.dumps({"jobs": [{"id": 5, "title": "Engineer", "location": {"name": "Remote"}, "absolute_url": "https://gh/5",
                                                      "content": "&lt;p&gt;Next.js&lt;/p&gt;", "updated_at": "2026-12-01T00:00:00Z"}]}),
    "api.lever.co": json.dumps([{"id": "6", "text": "Web Dev", "categories": {"location": "Islamabad"}, "workplaceType": "onsite",
                                 "hostedUrl": "https://lever/6", "applyUrl": "https://lever/6/apply", "descriptionPlain": "React", "lists": [], "createdAt": 1764547200000}]),
    "himalayas.app": json.dumps({"jobs": [{"title": "React Developer", "companyName": "H8", "locationRestrictions": [], "description": "<p>React. Email careers@h8.dev</p>",
                                           "applicationLink": "https://himalayas.app/h8/1", "guid": "https://himalayas.app/h8/1", "pubDate": "1796649396"}]}),
    "jobicy.com": json.dumps({"jobs": [{"id": "9", "jobTitle": "Frontend Engineer", "companyName": "J9", "jobGeo": "APAC", "url": "https://jobicy.com/9",
                                        "jobDescription": "<p>Vue and React</p>", "pubDate": "2026-12-07T05:06:22+00:00"}]}),
    "api.ashbyhq.com": json.dumps({"jobs": [{"id": "7", "title": "AI Engineer", "location": "Remote", "isRemote": True, "jobUrl": "https://ashby/7",
                                             "applyUrl": "https://ashby/7/apply", "descriptionPlain": "LangChain", "publishedAt": "2026-12-01T00:00:00Z"}]}),
}


def client():
    def handler(req: httpx.Request):
        host = req.url.host
        if host == "boom.example":
            return httpx.Response(500)
        return httpx.Response(200, text=FEEDS[host])
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_every_source_parses():
    prefs = Preferences(companies_greenhouse=["acme"], companies_lever=["lev"], companies_ashby=["ash"])
    jobs, report = sources.fetch_all(prefs, client())
    titles = {j.source.split(" ")[0]: j for j in jobs}
    assert set(report) == {"RemoteOK", "Remotive", "Arbeitnow", "We Work Remotely", "Himalayas", "Jobicy", "Greenhouse (acme)", "Lever (lev)", "Ashby (ash)"}
    assert all("error" not in v for v in report.values()), report
    ro = titles["RemoteOK"]
    assert ro.description.startswith("Build UIs") and ro.apply_email == "hire@r1.io" and ro.posted_at.year == 2026
    assert titles["Remotive"].description == "- Node"
    w = [j for j in jobs if j.source == "We Work Remotely"][0]
    assert w.company == "R4" and w.title == "Senior React Engineer" and w.posted_at is not None
    assert titles["Lever"].apply_url.endswith("/apply") and titles["Lever"].location == "Islamabad"
    assert titles["Ashby"].remote is True
    assert len({j.id for j in jobs}) == len(jobs) == 11 - 2  # 3 WWR feeds return the same item, one id


def test_a_broken_source_does_not_stop_the_rest(monkeypatch):
    from app.infra.sources import weworkremotely
    monkeypatch.setattr(weworkremotely, "FEEDS", ["https://boom.example/feed.rss"])
    jobs, report = sources.fetch_all(Preferences(), client())
    assert report["We Work Remotely"].startswith("error")
    assert report["RemoteOK"] == "1 jobs"


def test_apply_email_needs_context():
    assert sources.apply_email("Questions? Write to press@x.com about our launch.") == ""
    assert sources.apply_email("Please send your resume to careers@x.com.") == "careers@x.com"


def test_new_sources_and_hiring_mailboxes():
    jobs, _ = sources.fetch_all(Preferences(), client())
    by = {j.source: j for j in jobs}
    assert by["Himalayas"].location == "Worldwide" and by["Himalayas"].apply_email == "careers@h8.dev"
    assert by["Jobicy"].location == "APAC" and by["Jobicy"].apply_email == ""


def test_apply_email_rules():
    from app.infra.sources.base import apply_email

    assert apply_email("Questions? Write to support@acme.io") == ""
    assert apply_email("Contact jobs@acme.io") == "jobs@acme.io"
    assert apply_email("Send your CV to jane [at] acme [dot] co [dot] uk") == "jane@acme.co.uk"
    assert apply_email("no-reply@acme.io will confirm your application") == ""
    # a real posting (G-P): the careers@ address is only for disability accommodations; applying is via a link
    gp = ("G-P also is committed to providing reasonable accommodations to individuals with disabilities. If you need an "
          "accommodation due to a disability during the interview process, please contact us at careers@g-p.com. To apply: https://x")
    assert apply_email(gp) == ""
