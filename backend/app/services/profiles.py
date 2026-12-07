"""Your resume and preferences. The real resume lives only in the database; a fresh database starts from
data/resume_seed.json if it exists (local, gitignored) or the anonymized sample in the repo."""

import json
from pathlib import Path

from app.domain.models import Profile, Resume
from app.services.context import Context

_DATA = Path(__file__).resolve().parents[1] / "data"


def seed_file() -> Path:
    own = _DATA / "resume_seed.json"
    return own if own.exists() else _DATA / "resume_sample.json"


class Profiles:
    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx

    def get(self) -> Profile:
        p = self.ctx.store.get_profile()
        if p is None:
            p = Profile(resume=Resume.model_validate(json.loads(seed_file().read_text())))
            self.ctx.store.save_profile(p)
        return p

    def save(self, p: Profile) -> Profile:
        self.ctx.store.save_profile(p)
        return p
