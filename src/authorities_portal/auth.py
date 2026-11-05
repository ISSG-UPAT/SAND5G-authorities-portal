"""Cookie-based login for the authorities dashboard.

Opt-in (no-op unless AUTHORITY_SECRET_KEY / AUTHORITY_USERNAME /
AUTHORITY_PASSWORD are all set), Fernet-signed session cookie via
`crypto.py`, and a LoginRequired exception handled by a redirect
registered in app.py.
"""
from __future__ import annotations

import hmac

from fastapi import APIRouter, Cookie, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from .crypto import make_session_token, verify_session_token

from . import state
from .templating import templates

router = APIRouter(tags=["auth"])

_COOKIE = "authority_session"
_COOKIE_MAX_AGE = 8 * 3600  # 8 h


class LoginRequired(HTTPException):
    def __init__(self, next_url: str = "/"):
        super().__init__(status_code=303, detail="login required")
        self.next_url = _safe_next(next_url)


def _safe_next(next_url: str) -> str:
    """Only ever redirect to a same-site relative path, never to an absolute URL."""
    if next_url.startswith("/") and not next_url.startswith("//"):
        return next_url
    return "/"


def _auth_enabled() -> bool:
    s = state.get_settings()
    return bool(s.authority_secret_key and s.authority_username and s.authority_password)


def require_authority(request: Request, authority_session: str | None = Cookie(default=None)) -> None:
    if not _auth_enabled():
        return
    username = None
    if authority_session:
        secret_key = state.get_settings().authority_secret_key
        username = verify_session_token(secret_key, authority_session)  # type: ignore[arg-type]
    if not username:
        raise LoginRequired(next_url=str(request.url.path))
    request.state.username = username


@router.get("/login")
def login_page(request: Request, next: str = "/", error: str = ""):
    return templates.TemplateResponse(
        request, "login.html", {"next": _safe_next(next), "error": error}
    )


@router.post("/login")
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next: str = Form("/"),
):
    s = state.get_settings()
    next = _safe_next(next)
    if not _auth_enabled():
        return RedirectResponse(next, status_code=303)

    valid = hmac.compare_digest(username, s.authority_username or "") and \
        hmac.compare_digest(password, s.authority_password or "")

    if not valid:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"next": next, "error": "Invalid username or password."},
            status_code=401,
        )

    token = make_session_token(s.authority_secret_key, username)  # type: ignore[arg-type]
    resp = RedirectResponse(next, status_code=303)
    resp.set_cookie(
        _COOKIE,
        token,
        max_age=_COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )
    return resp


@router.post("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(_COOKIE)
    return resp
