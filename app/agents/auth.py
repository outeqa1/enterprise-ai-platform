"""Local bearer-token identities; all protected endpoints fail closed by default."""

import json
import re
import secrets

from fastapi import Cookie, Header, HTTPException

from app.config import get_settings
from app.agents.sessions import COOKIE_NAME, session_owner


def authenticate(authorization: str | None = Header(default=None), session: str | None = Cookie(default=None, alias=COOKIE_NAME)) -> str:
    if not isinstance(authorization, str):
        owner = session_owner(session)
        if owner:
            return owner
    try:
        users = json.loads(get_settings().agent_users_json)
        if not isinstance(users, dict) or not users:
            raise ValueError("No user credentials configured")
        if any(not isinstance(k, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", k)
               or not isinstance(v, str) or len(v) < 32 or not v.isascii() for k, v in users.items()):
            raise ValueError("Invalid credential configuration")
    except (ValueError, TypeError):
        raise HTTPException(status_code=503, detail="Agent authentication is not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    token = authorization[7:]
    if not token.isascii():
        raise HTTPException(status_code=401, detail="Invalid credentials")
    match = None
    for owner, secret in users.items():
        if secrets.compare_digest(token, secret):
            if match is not None:
                raise HTTPException(status_code=503, detail="Duplicate agent credentials")
            match = owner
    if match is None:
        raise HTTPException(status_code=401, detail="Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
    return match
