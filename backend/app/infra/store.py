"""Persistence. PgStore for production (Neon Postgres), MemoryStore for tests and local dev.
Applications are written with an atomic status change, so the daily cron and a click in the dashboard
can never send the same application twice."""

import json
import threading
from datetime import datetime, timedelta, timezone
from typing import Protocol

from app.domain.models import Application, Job, Profile

DDL = """
CREATE TABLE IF NOT EXISTS profile (id int PRIMARY KEY DEFAULT 1 CHECK (id = 1), data jsonb NOT NULL, updated_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS jobs (
  id text PRIMARY KEY, source text NOT NULL, title text NOT NULL, company text NOT NULL, location text NOT NULL DEFAULT '',
  remote boolean NOT NULL DEFAULT false, url text NOT NULL, apply_url text NOT NULL DEFAULT '', apply_email text NOT NULL DEFAULT '',
  description text NOT NULL DEFAULT '', posted_at timestamptz, quick_score int NOT NULL DEFAULT 0,
  status text NOT NULL DEFAULT 'new', created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX IF NOT EXISTS jobs_status_score ON jobs (status, quick_score DESC);
ALTER TABLE jobs ADD COLUMN IF NOT EXISTS email_source text NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS applications (
  job_id text PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE, data jsonb NOT NULL, status text NOT NULL,
  applied_at timestamptz, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS events (id bigserial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(), kind text NOT NULL, message text NOT NULL);
-- One owner only: "owner" is always true and unique, so a second row can never be inserted.
CREATE TABLE IF NOT EXISTS users (
  id serial PRIMARY KEY, owner boolean NOT NULL DEFAULT true UNIQUE CHECK (owner), email text NOT NULL UNIQUE,
  password_hash text NOT NULL, failed_logins int NOT NULL DEFAULT 0, locked_until timestamptz, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS sessions (
  token_hash text PRIMARY KEY, user_id int NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now());
"""


class Store(Protocol):
    def get_profile(self) -> Profile | None: ...
    def save_profile(self, p: Profile) -> None: ...
    def upsert_jobs(self, jobs: list[Job]) -> int: ...
    def list_jobs(self, status: str | None = None, limit: int = 200) -> list[Job]: ...
    def get_job(self, job_id: str) -> Job | None: ...
    def set_job_status(self, job_id: str, status: str) -> None: ...
    def save_application(self, a: Application) -> None: ...
    def get_application(self, job_id: str) -> Application | None: ...
    def claim_for_sending(self, job_id: str) -> bool: ...
    def applied_today(self) -> int: ...
    def log(self, kind: str, message: str) -> None: ...
    def events(self, limit: int = 30) -> list[dict]: ...
    def logged_today(self, kind: str) -> bool: ...
    def prune_filtered(self, days: int = 30) -> int: ...
    def set_apply_email(self, job_id: str, email: str, source: str) -> None: ...
    # auth (one owner account, hashed session tokens)
    def has_user(self) -> bool: ...
    def create_owner(self, email: str, password_hash: str) -> int | None: ...
    def get_user(self, email: str) -> dict | None: ...
    def set_login_failures(self, user_id: int, failed: int, locked_until: datetime | None) -> None: ...
    def create_session(self, token_hash: str, user_id: int, expires_at: datetime) -> None: ...
    def session_user(self, token_hash: str) -> dict | None: ...
    def delete_session(self, token_hash: str) -> None: ...


def _day_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


class MemoryStore:
    def __init__(self) -> None:
        self.profile: Profile | None = None
        self.jobs: dict[str, Job] = {}
        self.apps: dict[str, Application] = {}
        self.sending: set[str] = set()
        self._events: list[dict] = []
        self._lock = threading.Lock()
        self.users: dict[str, dict] = {}
        self.sessions: dict[str, dict] = {}

    def get_profile(self):
        return self.profile

    def save_profile(self, p):
        self.profile = p

    def upsert_jobs(self, jobs):
        new = 0
        for j in jobs:
            if j.id not in self.jobs:
                self.jobs[j.id] = j.model_copy(update={"created_at": datetime.now(timezone.utc),
                                                       "email_source": j.email_source or ("posting" if j.apply_email else "")})
                new += 1
        return new

    def list_jobs(self, status=None, limit=200):
        js = [j for j in self.jobs.values() if status is None or j.status == status]
        return sorted(js, key=lambda j: j.quick_score, reverse=True)[:limit]

    def get_job(self, job_id):
        return self.jobs.get(job_id)

    def set_job_status(self, job_id, status):
        if job_id in self.jobs:
            self.jobs[job_id] = self.jobs[job_id].model_copy(update={"status": status})

    def save_application(self, a):
        self.apps[a.job_id] = a
        self.set_job_status(a.job_id, a.status)

    def get_application(self, job_id):
        return self.apps.get(job_id)

    def claim_for_sending(self, job_id):
        with self._lock:
            a = self.apps.get(job_id)
            if not a or a.status != "prepared" or job_id in self.sending:
                return False
            self.sending.add(job_id)
            return True

    def applied_today(self):
        start = _day_start()
        return sum(1 for a in self.apps.values() if a.applied_at and a.applied_at >= start and a.channel == "email")

    def log(self, kind, message):
        self._events.append({"at": datetime.now(timezone.utc).isoformat(), "kind": kind, "message": message})

    def events(self, limit=30):
        return list(reversed(self._events))[:limit]

    def prune_filtered(self, days=30):
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        old = [k for k, j in self.jobs.items() if j.status == "filtered" and j.created_at and j.created_at < cutoff]
        for k in old:
            del self.jobs[k]
        return len(old)

    def logged_today(self, kind):
        start = _day_start().isoformat()
        return any(e["kind"] == kind and e["at"] >= start for e in self._events)

    def set_apply_email(self, job_id, email, source):
        if job_id in self.jobs:
            self.jobs[job_id] = self.jobs[job_id].model_copy(update={"apply_email": email, "email_source": source})

    def has_user(self):
        return bool(self.users)

    def create_owner(self, email, password_hash):
        with self._lock:
            if self.users:
                return None
            self.users[email] = {"id": 1, "email": email, "password_hash": password_hash, "failed_logins": 0, "locked_until": None}
            return 1

    def get_user(self, email):
        u = self.users.get(email)
        return dict(u) if u else None

    def set_login_failures(self, user_id, failed, locked_until):
        for u in self.users.values():
            if u["id"] == user_id:
                u.update(failed_logins=failed, locked_until=locked_until)

    def create_session(self, token_hash, user_id, expires_at):
        self.sessions[token_hash] = {"user_id": user_id, "expires_at": expires_at}

    def session_user(self, token_hash):
        s = self.sessions.get(token_hash)
        if not s or s["expires_at"] <= datetime.now(timezone.utc):
            return None
        u = next((u for u in self.users.values() if u["id"] == s["user_id"]), None)
        return {"id": u["id"], "email": u["email"]} if u else None

    def delete_session(self, token_hash):
        self.sessions.pop(token_hash, None)


class PgStore:
    def __init__(self, url: str) -> None:
        from psycopg_pool import ConnectionPool

        self.pool = ConnectionPool(url, min_size=0, max_size=4, open=True, kwargs={"autocommit": True})
        with self.pool.connection() as c:
            c.execute(DDL)

    def _q(self, sql: str, args=(), fetch: str | None = None):
        with self.pool.connection() as c:
            cur = c.execute(sql, args)
            if fetch == "one":
                return cur.fetchone()
            if fetch == "all":
                return cur.fetchall()
            return cur.rowcount

    def get_profile(self):
        row = self._q("SELECT data FROM profile WHERE id = 1", fetch="one")
        return Profile.model_validate(row[0]) if row else None

    def save_profile(self, p):
        self._q("INSERT INTO profile (id, data) VALUES (1, %s) ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data, updated_at = now()",
                (json.dumps(p.model_dump(mode="json")),))

    def upsert_jobs(self, jobs):
        new = 0
        with self.pool.connection() as c:
            for j in jobs:
                cur = c.execute(
                    """INSERT INTO jobs (id, source, title, company, location, remote, url, apply_url, apply_email, email_source, description, posted_at, quick_score, status)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING""",
                    (j.id, j.source, j.title[:300], j.company[:300], j.location[:300], j.remote, j.url, j.apply_url, j.apply_email,
                     j.email_source or ("posting" if j.apply_email else ""), j.description[:20000], j.posted_at, j.quick_score, j.status))
                new += cur.rowcount
        return new

    _COLS = "id, source, title, company, location, remote, url, apply_url, apply_email, email_source, description, posted_at, quick_score, status, created_at"

    def _job(self, r) -> Job:
        keys = [k.strip() for k in self._COLS.split(",")]
        return Job(**dict(zip(keys, r)))

    def list_jobs(self, status=None, limit=200):
        if status:
            rows = self._q(f"SELECT {self._COLS} FROM jobs WHERE status = %s ORDER BY quick_score DESC, created_at DESC LIMIT %s", (status, limit), "all")
        else:
            rows = self._q(f"SELECT {self._COLS} FROM jobs ORDER BY quick_score DESC, created_at DESC LIMIT %s", (limit,), "all")
        return [self._job(r) for r in rows]

    def get_job(self, job_id):
        r = self._q(f"SELECT {self._COLS} FROM jobs WHERE id = %s", (job_id,), "one")
        return self._job(r) if r else None

    def set_job_status(self, job_id, status):
        self._q("UPDATE jobs SET status = %s WHERE id = %s", (status, job_id))

    def save_application(self, a):
        with self.pool.connection() as c, c.transaction():
            c.execute("""INSERT INTO applications (job_id, data, status, applied_at) VALUES (%s, %s, %s, %s)
                         ON CONFLICT (job_id) DO UPDATE SET data = EXCLUDED.data, status = EXCLUDED.status, applied_at = EXCLUDED.applied_at""",
                      (a.job_id, json.dumps(a.model_dump(mode="json")), a.status, a.applied_at))
            c.execute("UPDATE jobs SET status = %s WHERE id = %s", (a.status, a.job_id))

    def get_application(self, job_id):
        r = self._q("SELECT data FROM applications WHERE job_id = %s", (job_id,), "one")
        return Application.model_validate(r[0]) if r else None

    def claim_for_sending(self, job_id):
        # Only one caller can move prepared -> sending; everyone else gets 0 rows.
        return self._q("UPDATE applications SET status = 'sending' WHERE job_id = %s AND status = 'prepared'", (job_id,)) == 1

    def applied_today(self):
        r = self._q("SELECT count(*) FROM applications WHERE status = 'applied' AND applied_at >= %s AND data->>'channel' = 'email'", (_day_start(),), "one")
        return int(r[0])

    def log(self, kind, message):
        self._q("INSERT INTO events (kind, message) VALUES (%s, %s)", (kind, message[:1000]))
        self._q("DELETE FROM events WHERE at < %s", (datetime.now(timezone.utc) - timedelta(days=30),))

    def events(self, limit=30):
        rows = self._q("SELECT at, kind, message FROM events ORDER BY id DESC LIMIT %s", (limit,), "all")
        return [{"at": r[0].isoformat(), "kind": r[1], "message": r[2]} for r in rows]

    def prune_filtered(self, days=30):
        # jobs that never fit are kept for a month so the free Neon database doesn't fill up
        return self._q("DELETE FROM jobs WHERE status = 'filtered' AND created_at < %s", (datetime.now(timezone.utc) - timedelta(days=days),))

    def logged_today(self, kind):
        return self._q("SELECT 1 FROM events WHERE kind = %s AND at >= %s LIMIT 1", (kind, _day_start()), "one") is not None

    def set_apply_email(self, job_id, email, source):
        self._q("UPDATE jobs SET apply_email = %s, email_source = %s WHERE id = %s", (email, source, job_id))

    def has_user(self):
        return self._q("SELECT 1 FROM users LIMIT 1", fetch="one") is not None

    def create_owner(self, email, password_hash):
        r = self._q("INSERT INTO users (email, password_hash) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING id",
                    (email, password_hash), "one")
        return r[0] if r else None

    def get_user(self, email):
        r = self._q("SELECT id, email, password_hash, failed_logins, locked_until FROM users WHERE email = %s", (email,), "one")
        return dict(zip(("id", "email", "password_hash", "failed_logins", "locked_until"), r)) if r else None

    def set_login_failures(self, user_id, failed, locked_until):
        self._q("UPDATE users SET failed_logins = %s, locked_until = %s WHERE id = %s", (failed, locked_until, user_id))

    def create_session(self, token_hash, user_id, expires_at):
        self._q("DELETE FROM sessions WHERE expires_at < now()")
        self._q("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)", (token_hash, user_id, expires_at))

    def session_user(self, token_hash):
        r = self._q("""SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id
                       WHERE s.token_hash = %s AND s.expires_at > now()""", (token_hash,), "one")
        return {"id": r[0], "email": r[1]} if r else None

    def delete_session(self, token_hash):
        self._q("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))
