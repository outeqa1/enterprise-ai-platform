"""Short-lived, revocable local browser sessions held in process memory."""
import secrets
import threading
from time import monotonic

COOKIE_NAME = 'enterprise_session'
SESSION_SECONDS = 8 * 60 * 60
_sessions: dict[str, tuple[str, float]] = {}
_lock = threading.Lock()


def create_session(owner: str) -> str:
    token = secrets.token_urlsafe(32)
    now = monotonic()
    with _lock:
        for key, (_, expiry) in list(_sessions.items()):
            if expiry <= now:
                del _sessions[key]
        _sessions[token] = (owner, now + SESSION_SECONDS)
    return token


def session_owner(token: str | None) -> str | None:
    if not isinstance(token, str):
        return None
    with _lock:
        item = _sessions.get(token)
        if item and item[1] > monotonic():
            return item[0]
        _sessions.pop(token, None)
    return None


def revoke_session(token: str | None) -> None:
    if isinstance(token, str):
        with _lock:
            _sessions.pop(token, None)
