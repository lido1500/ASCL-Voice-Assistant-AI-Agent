"""API dependencies (auth, shared state access)."""
from __future__ import annotations

from fastapi import Header, HTTPException, status

from ..settings import get_settings


def require_admin(x_admin_token: str = Header(..., alias="X-Admin-Token")) -> None:
    if x_admin_token != get_settings().admin_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid admin token",
        )
