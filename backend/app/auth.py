"""Supabase Auth verification.

The frontend signs in with Supabase and sends the access token as a Bearer header. We verify it
with the project's JWKS (asymmetric keys) or, for older projects, the legacy HS256 JWT secret.
Without SUPABASE_URL configured the API runs as a single local developer user.
"""

from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import get_settings

bearer = HTTPBearer(auto_error=False)
DEV_USER_ID = "local-dev"


@dataclass
class User:
    id: str
    email: str | None = None


@lru_cache
def _jwks_client() -> jwt.PyJWKClient:
    url = f"{get_settings().supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    return jwt.PyJWKClient(url, cache_keys=True)


def _decode(token: str) -> dict:
    settings = get_settings()
    if settings.supabase_jwt_secret and jwt.get_unverified_header(token).get("alg") == "HS256":
        return jwt.decode(token, settings.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
    key = _jwks_client().get_signing_key_from_jwt(token)
    return jwt.decode(token, key.key, algorithms=["RS256", "ES256"], audience="authenticated")


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> User:
    if not get_settings().auth_enabled:
        return User(id=DEV_USER_ID, email="dev@localhost")
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token")
    try:
        claims = _decode(creds.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"Invalid token: {exc}") from exc
    return User(id=claims["sub"], email=claims.get("email"))
