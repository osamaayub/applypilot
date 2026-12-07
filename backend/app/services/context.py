"""What every service needs, in one place: storage, the AI chains, settings, and the outside effects
(reading job boards, sending email, reading a company's website). Tests swap any of these for fakes."""

from collections.abc import Callable
from dataclasses import dataclass, field

from app.core.config import Settings
from app.domain.models import Profile
from app.infra import careers, mailer
from app.infra.sources import fetch_all
from app.infra.store import Store


class AgentError(Exception):
    """A problem the user can act on (shown as a 4xx with this message)."""


@dataclass
class Context:
    store: Store
    chains: dict | None
    settings: Settings
    fetch: Callable = field(default=fetch_all)
    send: Callable = field(default=mailer.send)
    lookup_email: Callable[[str], str] = field(default=lambda domain: _with_client(careers.find_hiring_email, domain))
    read_site: Callable[[str], str] = field(default=lambda website: _with_client(careers.homepage_text, website))


def _with_client(fn, arg):
    import httpx

    with httpx.Client() as c:
        return fn(c, arg)
