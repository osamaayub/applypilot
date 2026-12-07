from app.domain import auth
from app.infra.store import MemoryStore
from app.services.auth import Auth, AuthError


def test_hash_and_verify():
    h = auth.hash_password("a long password")
    assert h.startswith("scrypt$") and "a long password" not in h
    assert auth.verify_password("a long password", h)
    assert not auth.verify_password("A long password", h)
    assert not auth.verify_password("x", "garbage")


def test_new_credentials_rules():
    assert auth.check_new_credentials("me@example.com", "short")
    assert auth.check_new_credentials("not-an-email", "a long password")
    assert auth.check_new_credentials("me@example.com", "me@example.com")
    assert auth.check_new_credentials("me@example.com", "a long password") is None


def test_store_keeps_only_token_hashes():
    store = MemoryStore()
    s = Auth(store).signup("me@example.com", "a long password")
    assert s.token not in store.sessions and auth.token_hash(s.token) in store.sessions


def test_signup_validation_message():
    try:
        Auth(MemoryStore()).signup("me@example.com", "short")
    except AuthError as e:
        assert e.status == 422 and "10 characters" in str(e)
    else:
        raise AssertionError("expected AuthError")
