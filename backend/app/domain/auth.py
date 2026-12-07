"""Password and session-token rules. Pure functions, standard library only.

Passwords are hashed with scrypt (memory-hard, built into Python). Session tokens are random; the database
stores only their SHA-256, so a leaked database row cannot be used to sign in."""

import hashlib
import hmac
import re
import secrets

N, R, P = 2**14, 8, 1
MIN_PASSWORD = 10
MAX_PASSWORD = 200
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P, dklen=32)
    return f"scrypt${N}${R}${P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(dk) // 2)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got.hex(), dk)


# Checked against when the email is unknown, so a wrong email takes as long as a wrong password.
DUMMY_HASH = hash_password(secrets.token_hex(16))


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_email(email: str) -> str:
    return email.strip().lower()


def check_new_credentials(email: str, password: str) -> str | None:
    """Returns an error message, or None when the email and password are acceptable for a new account."""
    if not EMAIL.match(normalize_email(email)) or len(email) > 254:
        return "Enter a valid email address."
    if len(password) < MIN_PASSWORD:
        return f"Use at least {MIN_PASSWORD} characters for the password."
    if len(password) > MAX_PASSWORD:
        return f"Use at most {MAX_PASSWORD} characters for the password."
    if password.strip().lower() == normalize_email(email):
        return "The password cannot be your email address."
    return None
