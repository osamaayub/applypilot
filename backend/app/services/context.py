"""What every service needs, in one place: storage, the AI chains, settings, and the two outside effects
(reading job boards, sending email). Tests swap any of these for fakes."""

from collections.abc import Callable
from dataclasses import dataclass, field

from app.core.config import Settings
from app.domain.models import Profile
from app.infra import mailer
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
