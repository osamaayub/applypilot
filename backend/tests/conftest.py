import json
import os
from pathlib import Path

os.environ.setdefault("GROQ_API_KEY", "test-key")
os.environ.pop("DATABASE_URL", None)

import pytest  # noqa: E402
from langchain_core.runnables import RunnableLambda  # noqa: E402

from app.services.agent import Agent  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.infra.llm import BulletOut, LetterOut, MatchOut, SkillOrder, TailorOut  # noqa: E402
from app.domain.models import Job, Profile, Requirement, Resume  # noqa: E402
from app.infra.store import MemoryStore  # noqa: E402

SEED = json.loads((Path(__file__).parents[1] / "app" / "data" / "resume_sample.json").read_text())


@pytest.fixture
def resume() -> Resume:
    return Resume.model_validate(SEED)


def fake_chains(resume: Resume, *, letter=None, bullets_override=None, headline="Full-Stack Software Engineer | React, Next.js, Node.js"):
    def match(_):
        return MatchOut(requirements=[
            Requirement(skill="React", importance="must", verdict="yes", quote="Refactored React state management and component rendering with custom hooks"),
            Requirement(skill="Node.js", importance="must", verdict="yes", quote="React, Node.js, Express and MongoDB"),
            Requirement(skill="GraphQL", importance="nice", verdict="yes", quote="Built GraphQL APIs for 10 million users"),  # invented
            Requirement(skill="Kubernetes", importance="nice", verdict="no", quote=None),
        ])

    def tailor(_):
        bl = [BulletOut(id=i, text=t) for i, t in resume.bullets()]
        bl[0] = BulletOut(id="e0.0", text="Redesigned settings and responsive navigation for a multi-role platform with 500+ active users, cutting navigation friction by 40%.")
        bl[1] = BulletOut(id="e0.1", text="Refactored React state with Redux and GraphQL, improving performance by 30%.")  # adds GraphQL
        bl[2] = BulletOut(id="e0.2", text="Built a Test Library across 9,999+ records, reducing lookup time by 50%.")  # changes a number
        if bullets_override:
            bl = bullets_override
        skills = [SkillOrder(group=g.group, items=list(reversed(g.items))) for g in resume.skills]
        return TailorOut(headline=headline, summary="Full-Stack Software Engineer with 2+ years of experience building production web applications.",
                         skills=skills, bullets=bl)

    def letter_fn(_):
        return LetterOut(paragraphs=letter or [
            "I am excited about the Full-Stack Engineer role at Acme because you build tools developers love.",
            "At Cogilent I implemented Clerk role-based access control, reducing unauthorized API endpoint requests by 30%. I also led a team of 12 engineers.",
            "I have shipped Kubernetes clusters for years.",
            "I would welcome a call to talk about how I can help.",
        ])

    return {"match": RunnableLambda(match), "letter": RunnableLambda(letter_fn), "tailor": RunnableLambda(tailor)}


class Sent(list):
    def __call__(self, settings, msg):
        self.append(msg)


@pytest.fixture
def settings() -> Settings:
    return Settings(groq_api_key="x", smtp_user="me@gmail.com", smtp_password="app-pass", cron_secret="cron-test")


def job(**kw) -> Job:
    base = dict(id="j1", source="Test", title="Full-Stack Engineer", company="Acme", location="Remote", remote=True,
                url="https://acme.example/jobs/1", apply_url="https://acme.example/jobs/1", apply_email="jobs@acme.example",
                description="We need React, Node.js and TypeScript. Kubernetes is a plus. Send your CV to jobs@acme.example.", quick_score=80)
    base.update(kw)
    return Job(**base)


@pytest.fixture
def agent(resume, settings):
    store = MemoryStore()
    store.save_profile(Profile(resume=resume))
    sent = Sent()
    a = Agent(store=store, chains=fake_chains(resume), settings=settings, fetch=lambda prefs: ([], {}), send=sent)
    a.lookup_email = lambda domain: ""  # tests never touch the network
    a.read_site = lambda url: ""
    a.sent = sent
    return a
