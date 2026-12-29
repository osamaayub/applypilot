"""Sign-up and sign-in for the owner of this ApplyPilot.

Only one account can ever exist: the first sign-up becomes the owner and sign-up closes for good
(the database enforces this too). Five wrong passwords lock sign-in for 15 minutes."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.domain import auth as rules
from app.infra.store import Store

SESSION_DAYS = 14
MAX_FAILURES = 5
LOCK_MINUTES = 15


class AuthError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class Session:
    token: str
    expires_at: datetime
    email: str


class Auth:
    def __init__(self, store: Store) -> None:
        self.store = store

    def signup_open(self) -> bool:
        return not self.store.has_user()

    def _session(self, user_id: int, email: str) -> Session:
        token = rules.new_token()
        expires = datetime.now(timezone.utc) + timedelta(days=SESSION_DAYS)
        self.store.create_session(rules.token_hash(token), user_id, expires)
        return Session(token=token, expires_at=expires, email=email)

    def signup(self, email: str, password: str) -> Session:
        if not self.signup_open():
            raise AuthError("Sign-up is closed. This ApplyPilot already has an owner.", 403)
        if err := rules.check_new_credentials(email, password):
            raise AuthError(err, 422)
        email = rules.normalize_email(email)
        user_id = self.store.create_owner(email, rules.hash_password(password))
        if user_id is None:  # someone else signed up a moment earlier
            raise AuthError("Sign-up is closed. This ApplyPilot already has an owner.", 403)
        self.store.log("auth", "Owner account created")
        return self._session(user_id, email)

    def login(self, email: str, password: str) -> Session:
        email = rules.normalize_email(email)
        user = self.store.get_user(email) if len(password) <= rules.MAX_PASSWORD else None
        now = datetime.now(timezone.utc)
        if user and user["locked_until"] and user["locked_until"] > now:
            minutes = max(1, int((user["locked_until"] - now).total_seconds() // 60) + 1)
            raise AuthError(f"Too many wrong attempts. Try again in {minutes} minutes.", 429)
        # Count the attempt before checking it, in one atomic step: parallel guesses can't slip past the limit.
        locked = None
        if user:
            allowed, locked = self.store.begin_login(user["id"], MAX_FAILURES, now, now + timedelta(minutes=LOCK_MINUTES))
            if not allowed:
                raise AuthError(f"Too many wrong attempts. Try again in {LOCK_MINUTES} minutes.", 429)
        ok = rules.verify_password(password, user["password_hash"] if user else rules.DUMMY_HASH)
        if not user or not ok:
            if locked:
                self.store.log("auth", "Sign-in locked for 15 minutes after 5 wrong passwords")
            raise AuthError("Wrong email or password.", 401)
        self.store.clear_login_failures(user["id"])
        return self._session(user["id"], user["email"])

    def me(self, token: str | None) -> dict | None:
        if not token or len(token) > 100:
            return None
        return self.store.session_user(rules.token_hash(token))

    def logout(self, token: str | None) -> None:
        if token and len(token) <= 100:
            self.store.delete_session(rules.token_hash(token))
