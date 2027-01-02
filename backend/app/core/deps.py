"""Reusable FastAPI authentication dependencies."""

from __future__ import annotations

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import API_KEY_PREFIX_LENGTH, decode_access_token, verify_api_key
from app.models import Device, User

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Could not validate credentials") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated user from a Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Authentication required")

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Token has expired") from exc
    except (jwt.PyJWTError, KeyError, TypeError, ValueError) as exc:
        raise _unauthorized("Invalid authentication token") from exc

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None:
        raise _unauthorized("User account not found")

    return user


def get_current_device(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
) -> Device:
    """Authenticate an IoT device (Raspberry Pi) using its X-API-Key header."""
    if not x_api_key or len(x_api_key) < API_KEY_PREFIX_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Valid device X-API-Key header is required.",
        )

    prefix = x_api_key[:API_KEY_PREFIX_LENGTH]
    candidates = db.scalars(select(Device).where(Device.api_key_prefix == prefix)).all()

    matched_device: Device | None = None
    for candidate in candidates:
        if verify_api_key(x_api_key, candidate.api_key_hash):
            matched_device = candidate
            break

    if matched_device is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid device API key.",
        )

    if not matched_device.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This device API key has been disabled.",
        )

    return matched_device
