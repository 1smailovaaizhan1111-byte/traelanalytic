import hmac

from fastapi import Header, HTTPException, Query

from .config import get_settings


def _check(expected: str, given: str | None) -> None:
    if expected and not (given and hmac.compare_digest(expected, given)):
        raise HTTPException(status_code=401, detail="Неверный токен")


def require_admin(x_admin_token: str | None = Header(default=None), token: str | None = Query(default=None)) -> None:
    _check(get_settings().admin_token, x_admin_token or token)
