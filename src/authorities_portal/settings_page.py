"""Settings page: point this tool at TheHive.

Write-only, encrypted-at-rest pattern backed by SettingsStore with this
tool's own AUTHORITY_EDITABLE_SETTINGS.
"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from .thehive import TheHiveError

from . import state
from .auth import require_authority
from .editable_settings import AUTHORITY_EDITABLE_SETTINGS
from .templating import templates

router = APIRouter(dependencies=[Depends(require_authority)])


@router.get("/settings-page", response_class=HTMLResponse)
async def settings_page(request: Request, saved: bool = False):
    store = state.get_settings_store()
    settings_status = store.status_for_ui(state.get_settings())
    return templates.TemplateResponse(
        request,
        "settings.html",
        {"settings_status": settings_status, "saved": saved, "active_page": "settings"},
    )


@router.post("/settings/update")
async def update_settings(request: Request):
    store = state.get_settings_store()
    form = await request.form()

    changed = False
    for meta in AUTHORITY_EDITABLE_SETTINGS:
        key = meta["key"]
        raw = form.get(key, "")
        value = str(raw).strip() if raw else ""
        if value:
            store.set(key, value)
            changed = True
        elif form.get(f"_clear_{key}"):
            store.delete(key)
            changed = True

    if changed:
        state.rebuild_thehive_client()
    return RedirectResponse("/settings-page?saved=1", status_code=303)


@router.post("/settings/test-connection", response_class=HTMLResponse)
async def test_connection(request: Request):
    client = state.get_thehive_client()
    if client is None:
        return templates.TemplateResponse(
            request,
            "_test_connection_result.html",
            {"ok": False, "message": "TheHive is not configured — set an API token above and save first."},
        )
    try:
        user = await client.get_current_user()
        version = await client.major_version()
    except TheHiveError as exc:
        return templates.TemplateResponse(
            request, "_test_connection_result.html", {"ok": False, "message": str(exc)}
        )
    return templates.TemplateResponse(
        request,
        "_test_connection_result.html",
        {
            "ok": True,
            "login": user.get("login") or user.get("name") or "(unknown user)",
            "organisation": user.get("organisation") or client.organization or "(default)",
            "version": version,
        },
    )
