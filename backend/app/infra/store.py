"""Persistence. PgStore for production (Neon Postgres), MemoryStore for tests and local dev.
Applications are written with an atomic status change, so the daily cron and a click in the dashboard
can never send the same application twice."""

import json
import threading
from datetime import datetime, timedelta, timezone
from typing import Protocol

from app.domain.filters import job_key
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

# The last things DDL adds. Extend this when DDL grows.
READY = """SELECT to_regclass('sessions') IS NOT NULL AND to_regclass('events') IS NOT NULL AND EXISTS (
           SELECT 1 FROM information_schema.columns WHERE table_schema = current_schema() AND table_name = 'jobs' AND column_name = 'email_source')"""
EDITABLE = ("prepared", "failed")  # an application that is being sent, or was sent, is never overwritten
DUPLICATE_DAYS = 180  # the same role at the same company counts as the same job for this long


class Store(Protocol):
    def get_profile(self) -> Profile | None: ...
    def save_profile(self, p: Profile) -> None: ...
    def upsert_jobs(self, jobs: list[Job]) -> int: ...
    def list_jobs(self, status: str | None = None, limit: int = 200) -> list[Job]: ...
    def get_job(self, job_id: str) -> Job | None: ...
    def set_job_status(self, job_id: str, status: str) -> None: ...
    def save_application(self, a: Application, replacing: tuple[str, ...] = EDITABLE) -> bool: ...
    def get_application(self, job_id: str) -> Application | None: ...
    def claim_for_sending(self, job_id: str) -> bool: ...
    def duplicate_of(self, job_id: str) -> Job | None: ...
    def known_keys(self) -> dict[str, set[str]]: ...
    def filtered_headers(self, since: datetime) -> list[Job]: ...
    def set_fit(self, rows: list[tuple[str, str, int]]) -> None: ...
    def counts(self) -> dict[str, int]: ...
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
    def begin_login(self, user_id: int, limit: int, now: datetime, lock_until: datetime) -> tuple[bool, datetime | None]: ...
    def clear_login_failures(self, user_id: int) -> None: ...
    def create_session(self, token_hash: str, user_id: int, expires_at: datetime) -> None: ...
    def session_user(self, token_hash: str) -> dict | None: ...
    def delete_session(self, token_hash: str) -> None: ...


def _day_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class MemoryStore:
    def __init__(self) -> None:
        self.profile: Profile | None = None
        self.jobs: dict[str, Job] = {}
        self.apps: dict[str, Application] = {}
        self._events: list[dict] = []
        self._lock = threading.RLock()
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

    def save_application(self, a, replacing=EDITABLE):
        with self._lock:
            old = self.apps.get(a.job_id)
            if old and old.status not in replacing:
                return False
            self.apps[a.job_id] = a
            self.set_job_status(a.job_id, a.status)
            return True

    def get_application(self, job_id):
        return self.apps.get(job_id)

    def claim_for_sending(self, job_id):
        with self._lock:
            a = self.apps.get(job_id)
            if not a or a.status not in EDITABLE or self.duplicate_of(job_id):
                return False
            self.apps[job_id] = a.model_copy(update={"status": "sending", "sending_at": datetime.now(timezone.utc), "error": ""})
            self.set_job_status(job_id, "sending")
            return True

    def duplicate_of(self, job_id):
        me = self.jobs.get(job_id)
        key = job_key(me.company, me.title) if me else ""
        cutoff = datetime.now(timezone.utc) - timedelta(days=DUPLICATE_DAYS)
        for a in self.apps.values():
            j = self.jobs.get(a.job_id)
            when = a.applied_at or a.sending_at or a.created_at
            if key and j and j.id != job_id and a.status in ("applied", "sending") and (not when or when > cutoff) and job_key(j.company, j.title) == key:
                return j
        return None

    def known_keys(self):
        out: dict[str, set[str]] = {}
        cutoff = datetime.now(timezone.utc) - timedelta(days=DUPLICATE_DAYS)
        for j in self.jobs.values():
            if j.status != "filtered" and (not j.created_at or j.created_at > cutoff) and (k := job_key(j.company, j.title)):
                out.setdefault(k, set()).add(j.id)
        return out

    def filtered_headers(self, since):
        return [j.model_copy(update={"description": ""}) for j in self.jobs.values()
                if j.status == "filtered" and ((j.posted_at or j.created_at) is None or _utc(j.posted_at or j.created_at) >= since)]

    def set_fit(self, rows):
        for job_id, status, score in rows:
            if job_id in self.jobs and self.jobs[job_id].status in ("new", "filtered"):
                self.jobs[job_id] = self.jobs[job_id].model_copy(update={"status": status, "quick_score": score})

    def counts(self):
        out: dict[str, int] = {}
        for j in self.jobs.values():
            out[j.status] = out.get(j.status, 0) + 1
        return out

    def applied_today(self):
        start = _day_start()
        return sum(1 for a in self.apps.values() if (a.status == "applied" and a.channel == "email" and a.applied_at and a.applied_at >= start)
                   or (a.status == "sending" and a.sending_at and a.sending_at >= start))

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

    def begin_login(self, user_id, limit, now, lock_until):
        with self._lock:
            u = next(u for u in self.users.values() if u["id"] == user_id)
            if u["locked_until"] and u["locked_until"] > now:
                return False, u["locked_until"]
            last = u["failed_logins"] + 1 >= limit
            u.update(failed_logins=0 if last else u["failed_logins"] + 1, locked_until=lock_until if last else None)
            return True, u["locked_until"]

    def clear_login_failures(self, user_id):
        for u in self.users.values():
            if u["id"] == user_id:
                u.update(failed_logins=0, locked_until=None)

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
            if c.execute(READY).fetchone()[0]:
                return
            with c.transaction():  # one at a time: two cold starts altering the tables at once deadlock
                c.execute("SELECT pg_advisory_xact_lock(727400)")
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
        if not jobs:
            return 0
        with self.pool.connection() as c, c.cursor() as cur:
            have = {r[0] for r in c.execute("SELECT id FROM jobs WHERE id = ANY(%s)", ([j.id for j in jobs],)).fetchall()}
            fresh = list({j.id: j for j in reversed(jobs) if j.id not in have}.values())
            if not fresh:
                return 0
            # one batch: a round trip per job took most of the function's 60 seconds
            cur.executemany(
                    """INSERT INTO jobs (id, source, title, company, location, remote, url, apply_url, apply_email, email_source, description, posted_at, quick_score, status)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING""",
                    [(j.id, j.source, j.title[:300], j.company[:300], j.location[:300], j.remote, j.url, j.apply_url, j.apply_email,
                     j.email_source or ("posting" if j.apply_email else ""), j.description[:20000], j.posted_at, j.quick_score, j.status) for j in fresh])
            return max(cur.rowcount, 0)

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

    def save_application(self, a, replacing=EDITABLE):
        with self.pool.connection() as c, c.transaction():
            cur = c.execute("""INSERT INTO applications (job_id, data, status, applied_at) VALUES (%s, %s, %s, %s)
                         ON CONFLICT (job_id) DO UPDATE SET data = EXCLUDED.data, status = EXCLUDED.status, applied_at = EXCLUDED.applied_at
                         WHERE applications.status = ANY(%s)""",
                            (a.job_id, json.dumps(a.model_dump(mode="json")), a.status, a.applied_at, list(replacing)))
            if cur.rowcount != 1:
                return False
            c.execute("UPDATE jobs SET status = %s WHERE id = %s", (a.status, a.job_id))
            return True

    def get_application(self, job_id):
        r = self._q("SELECT data, status FROM applications WHERE job_id = %s", (job_id,), "one")
        return Application.model_validate(r[0] | {"status": r[1]}) if r else None  # the column is the truth

    def claim_for_sending(self, job_id):
        # Only one caller can move an application to sending; everyone else gets 0 rows. The lock makes the
        # duplicate check safe too, when copies of one job from two boards are sent at the same moment.
        with self.pool.connection() as c, c.transaction():
            c.execute("SELECT pg_advisory_xact_lock(727401)")
            if self._duplicate(c, job_id):
                return False
            now = json.dumps({"sending_at": datetime.now(timezone.utc).isoformat(), "status": "sending", "error": ""})
            cur = c.execute("UPDATE applications SET status = 'sending', data = data || %s::jsonb WHERE job_id = %s AND status = ANY(%s)",
                            (now, job_id, list(EDITABLE)))
            if cur.rowcount != 1:
                return False
            c.execute("UPDATE jobs SET status = 'sending' WHERE id = %s", (job_id,))
            return True

    def _duplicate(self, c, job_id) -> str | None:
        me = c.execute("SELECT company, title FROM jobs WHERE id = %s", (job_id,)).fetchone()
        key = job_key(*me) if me else ""
        if not key:
            return None
        rows = c.execute("""SELECT j.id, j.company, j.title FROM applications a JOIN jobs j ON j.id = a.job_id
                            WHERE a.status IN ('applied', 'sending') AND j.id <> %s AND coalesce(a.applied_at, a.created_at) > %s""",
                         (job_id, datetime.now(timezone.utc) - timedelta(days=DUPLICATE_DAYS))).fetchall()
        return next((r[0] for r in rows if job_key(r[1], r[2]) == key), None)

    def duplicate_of(self, job_id):
        with self.pool.connection() as c:
            other = self._duplicate(c, job_id)
        return self.get_job(other) if other else None

    def known_keys(self):
        out: dict[str, set[str]] = {}
        for i, company, title in self._q("SELECT id, company, title FROM jobs WHERE status <> 'filtered' AND created_at > %s",
                                         (datetime.now(timezone.utc) - timedelta(days=DUPLICATE_DAYS),), "all"):
            if k := job_key(company, title):
                out.setdefault(k, set()).add(i)
        return out

    def filtered_headers(self, since):
        """Filtered jobs that are still recent, without their long descriptions."""
        cols = self._COLS.replace("description", "'' AS description")
        return [self._job(r) for r in self._q(f"SELECT {cols} FROM jobs WHERE status = 'filtered' AND coalesce(posted_at, created_at) >= %s", (since,), "all")]

    def set_fit(self, rows):
        if rows:
            with self.pool.connection() as c, c.cursor() as cur:
                cur.executemany("UPDATE jobs SET status = %s, quick_score = %s WHERE id = %s AND status IN ('new', 'filtered')",
                                [(status, score, i) for i, status, score in rows])

    def counts(self):
        return dict(self._q("SELECT status, count(*) FROM jobs GROUP BY status", fetch="all"))

    def applied_today(self):
        r = self._q("""SELECT count(*) FROM applications WHERE (status = 'applied' AND applied_at >= %s AND data->>'channel' = 'email')
                       OR (status = 'sending' AND (data->>'sending_at')::timestamptz >= %s)""", (_day_start(), _day_start()), "one")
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

    def begin_login(self, user_id, limit, now, lock_until):
        r = self._q("""UPDATE users SET failed_logins = CASE WHEN failed_logins + 1 >= %s THEN 0 ELSE failed_logins + 1 END,
                                        locked_until = CASE WHEN failed_logins + 1 >= %s THEN %s::timestamptz END
                       WHERE id = %s AND (locked_until IS NULL OR locked_until <= %s) RETURNING locked_until""",
                    (limit, limit, lock_until, user_id, now), "one")
        return (True, r[0]) if r else (False, None)

    def clear_login_failures(self, user_id):
        self._q("UPDATE users SET failed_logins = 0, locked_until = NULL WHERE id = %s", (user_id,))

    def create_session(self, token_hash, user_id, expires_at):
        self._q("DELETE FROM sessions WHERE expires_at < now()")
        self._q("INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (%s, %s, %s)", (token_hash, user_id, expires_at))

    def session_user(self, token_hash):
        r = self._q("""SELECT u.id, u.email FROM sessions s JOIN users u ON u.id = s.user_id
                       WHERE s.token_hash = %s AND s.expires_at > now()""", (token_hash,), "one")
        return {"id": r[0], "email": r[1]} if r else None

    def delete_session(self, token_hash):
        self._q("DELETE FROM sessions WHERE token_hash = %s", (token_hash,))
