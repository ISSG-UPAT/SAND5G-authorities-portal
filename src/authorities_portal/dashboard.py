"""The authorities dashboard: case register, CVE roll-up, reports/evidence
library, and the comment-on-case feature.

Case/CVE/report data comes from live TheHive queries; comments are a
working thread per case backed by `thehive.TheHiveClient.add_comment` /
`list_comments` — see `thehive.py` and ISSUE-comments.md for the known
problem with posting comments on cases owned by another operator org.
"""
from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from .thehive import TheHiveError

from . import aggregate, state
from .auth import require_authority
from .templating import templates

router = APIRouter(dependencies=[Depends(require_authority)])

_MAX_FEATURED = 4
_MAX_COMPACT = 10
_CVE_PAGE_SIZE = 20


def _username(request: Request) -> str:
    return getattr(request.state, "username", None) or "authority"


def _parse_date_boundary(value: str | None, *, end_of_day: bool) -> int | None:
    """Parse an HTML <input type=date> value ("YYYY-MM-DD") into an epoch-ms
    boundary for TheHive's _createdAt filter, UTC. Empty/invalid input means
    "no boundary" rather than an error, since this is an optional filter."""
    if not value:
        return None
    try:
        day = datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)
    except ValueError:
        return None
    if end_of_day:
        day = day + timedelta(days=1) - timedelta(milliseconds=1)
    return int(day.timestamp() * 1000)


def _with_hash(resp: Response) -> Response:
    """Tag a rendered partial with a hash of its body so the client can skip
    the DOM swap on a polling refresh when nothing actually changed (see the
    htmx:beforeSwap listener in dashboard.html) — avoids flicker and losing
    open <details>/scroll state on every "every {{ refresh_s }}s" tick."""
    resp.headers["X-Content-Hash"] = hashlib.sha256(resp.body).hexdigest()
    return resp


def _date_range_query(since: str | None, until: str | None) -> dict | None:
    predicates: list[dict] = []
    since_ms = _parse_date_boundary(since, end_of_day=False)
    until_ms = _parse_date_boundary(until, end_of_day=True)
    if since_ms is not None:
        predicates.append({"_gte": {"_field": "_createdAt", "_value": since_ms}})
    if until_ms is not None:
        predicates.append({"_lte": {"_field": "_createdAt", "_value": until_ms}})
    return {"_and": predicates} if predicates else None


async def _load_views(
    operator: str = "all", since: str | None = None, until: str | None = None
) -> list[dict]:
    """Cases are scoped per operator via TheHive's own organisation membership
    (X-Organisation header), not tags — see state.operators()/AUTHORITY_OPERATORS
    and TheHiveClient.search_cases()'s `organization` override. This requires
    the authorities' TheHive account to actually be a member of every
    configured operator org; see authorities-portal/README.md.
    """
    client = state.get_thehive_client()
    if client is None:
        return []
    ops = state.operators()
    query = _date_range_query(since, until)

    if operator != "all":
        org = next((org for name, org in ops if name == operator), None)
        if org is None:
            return []
        cases = await client.search_cases(query, organization=org)
        return [aggregate.to_view(c, operator, org) for c in cases]

    # "all": fan out across every configured operator org — each case is
    # labeled with whichever org's query actually returned it, not guessed
    # from tags. A case shared with multiple orgs is kept once (first org
    # that returned it wins). One org's membership not being granted yet (or
    # a bad THEHIVE_ORGANIZATION default on the final catch-all fetch below)
    # shouldn't blank the whole dashboard, so each fetch is individually
    # best-effort; only re-raise if every single one failed, so a real
    # connectivity problem is still surfaced rather than silently emptied.
    seen: dict[str, dict] = {}
    last_error: TheHiveError | None = None
    any_ok = False

    for name, org in ops:
        try:
            cases = await client.search_cases(query, organization=org)
        except TheHiveError as exc:
            last_error = exc
            continue
        any_ok = True
        for c in cases:
            cid = aggregate.case_id(c)
            if cid not in seen:
                seen[cid] = aggregate.to_view(c, name, org)

    # Catch cases not shared with any configured operator org at all (the
    # authorities account's own default org context) — same "Unassigned"
    # role the old tag-matching fallback played.
    try:
        default_cases = await client.search_cases(query)
    except TheHiveError as exc:
        last_error = exc
    else:
        any_ok = True
        for c in default_cases:
            cid = aggregate.case_id(c)
            if cid not in seen:
                seen[cid] = aggregate.to_view(c, "Unassigned")

    if not any_ok and last_error is not None:
        raise last_error

    return list(seen.values())


@router.get("/", response_class=HTMLResponse)
async def dashboard_page(request: Request):
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "operators": [name for name, _tag in state.operators()],
            "thehive_configured": state.get_thehive_client() is not None,
            "refresh_s": state.refresh_seconds(),
            "username": _username(request),
            "brfb_public_url": state.get_effective_setting(
                "brfb_public_url", state.get_settings().brfb_public_url
            ),
        },
    )


@router.get("/partials/cases", response_class=HTMLResponse)
async def partial_cases(
    request: Request,
    category: str = "all",
    operator: str = "all",
    since: str = "",
    until: str = "",
):
    client = state.get_thehive_client()
    if client is None:
        return _with_hash(
            templates.TemplateResponse(
                request, "_cases.html", {"configured": False, "cases": [], "compact": []}
            )
        )
    try:
        views = await _load_views(operator, since or None, until or None)
    except TheHiveError as exc:
        return _with_hash(
            templates.TemplateResponse(
                request, "_cases.html", {"configured": True, "error": str(exc), "cases": [], "compact": []}
            )
        )

    matched = aggregate.filter_cases(views, category=category, operator="all")
    ordered = aggregate.order_with_priority_first(matched)

    return _with_hash(
        templates.TemplateResponse(
            request,
            "_cases.html",
            {
                "configured": True,
                "match_count": len(ordered),
                "featured": ordered[:_MAX_FEATURED],
                "compact": ordered[_MAX_FEATURED : _MAX_FEATURED + _MAX_COMPACT],
                "thehive_public_url": state.get_effective_setting(
                    "thehive_public_url", state.get_settings().thehive_public_url
                ),
            },
        )
    )


@router.get("/partials/cves", response_class=HTMLResponse)
async def partial_cves(
    request: Request,
    operator: str = "all",
    since: str = "",
    until: str = "",
    cve_page: int = 1,
):
    client = state.get_thehive_client()
    if client is None:
        return _with_hash(
            templates.TemplateResponse(request, "_cves.html", {"configured": False, "rollup": []})
        )
    try:
        views = await _load_views(operator, since or None, until or None)
    except TheHiveError as exc:
        return _with_hash(
            templates.TemplateResponse(
                request, "_cves.html", {"configured": True, "error": str(exc), "rollup": []}
            )
        )

    full_rollup = aggregate.cve_rollup(views)
    total = len(full_rollup)
    total_pages = max(1, -(-total // _CVE_PAGE_SIZE))  # ceil div
    page = min(max(cve_page, 1), total_pages)
    start = (page - 1) * _CVE_PAGE_SIZE
    page_rollup = full_rollup[start : start + _CVE_PAGE_SIZE]

    return _with_hash(
        templates.TemplateResponse(
            request,
            "_cves.html",
            {
                "configured": True,
                "rollup": page_rollup,
                "total": total,
                "page": page,
                "total_pages": total_pages,
                "has_prev": page > 1,
                "has_next": page < total_pages,
            },
        )
    )


@router.get("/partials/reports", response_class=HTMLResponse)
async def partial_reports(
    request: Request,
    operator: str = "all",
    since: str = "",
    until: str = "",
):
    client = state.get_thehive_client()
    if client is None:
        return _with_hash(
            templates.TemplateResponse(request, "_reports.html", {"configured": False, "rows": []})
        )
    try:
        views = await _load_views(operator, since or None, until or None)
        rows = []
        for v in views[:30]:  # cap: an N+1 observable fetch per case, keep the page responsive
            try:
                observables = await client.list_observables(v["id"])
            except TheHiveError:
                continue
            for obs in observables:
                rows.append(
                    {
                        "case_id": v["id"],
                        "case_number": v["number"],
                        "operator": v["operator"],
                        "data_type": obs.get("dataType") or "other",
                        "label": obs.get("data") or obs.get("message") or "(no label)",
                    }
                )
    except TheHiveError as exc:
        return _with_hash(
            templates.TemplateResponse(
                request, "_reports.html", {"configured": True, "error": str(exc), "rows": []}
            )
        )
    return _with_hash(
        templates.TemplateResponse(request, "_reports.html", {"configured": True, "rows": rows})
    )


@router.get("/cases/{case_id}/comments", response_class=HTMLResponse)
async def get_comments(request: Request, case_id: str):
    """Always uses the client's own default org context (never an operator
    override) — this account was never made a member of any operator org,
    so it can only act on a case through sharing into its own org, not by
    pretending to be the operator org that case was discovered under.
    Confirmed against a live instance: X-Organisation: <operator> reads a
    case fine (200, full body) but returns "permissions": [] — zero
    permissions — on any write, even with search_cases(organization=...)
    correctly finding the case under that same header."""
    client = state.get_thehive_client()
    if client is None:
        raise HTTPException(503, "TheHive is not configured — see the Settings page")
    try:
        comments = await client.list_comments(case_id)
    except TheHiveError as exc:
        # Match every other partial's convention (200 + inline error) instead
        # of a 4xx/5xx — htmx 2.x's default responseHandling doesn't swap
        # error statuses into the DOM, so the earlier 502 silently hid this.
        return templates.TemplateResponse(
            request,
            "_comments.html",
            {"case_id": case_id, "comments": [], "error": str(exc)},
        )
    return templates.TemplateResponse(
        request,
        "_comments.html",
        {"case_id": case_id, "comments": [aggregate.normalize_comment(c) for c in comments]},
    )


@router.post("/cases/{case_id}/comments", response_class=HTMLResponse)
async def post_comment(request: Request, case_id: str, message: str = Form(...)):
    client = state.get_thehive_client()
    if client is None:
        raise HTTPException(503, "TheHive is not configured — see the Settings page")

    text = message.strip()
    if not text:
        resp = templates.TemplateResponse(
            request,
            "_comments.html",
            {
                "case_id": case_id,
                "comments": await _safe_list_comments(client, case_id),
                "error": "Comment can't be empty.",
            },
        )
        resp.headers["X-Comment-Error"] = "1"
        return resp
    if len(text) > 5000:
        text = text[:5000]

    username = _username(request)
    try:
        await client.add_comment(case_id, f"[Authority: {username}] {text}")
        comments = await client.list_comments(case_id)
    except TheHiveError as exc:
        resp = templates.TemplateResponse(
            request,
            "_comments.html",
            {
                "case_id": case_id,
                "comments": await _safe_list_comments(client, case_id),
                "error": str(exc),
            },
        )
        resp.headers["X-Comment-Error"] = "1"
        return resp
    return templates.TemplateResponse(
        request,
        "_comments.html",
        {"case_id": case_id, "comments": [aggregate.normalize_comment(c) for c in comments]},
    )


async def _safe_list_comments(client, case_id: str) -> list[dict]:
    try:
        comments = await client.list_comments(case_id)
    except TheHiveError:
        return []
    return [aggregate.normalize_comment(c) for c in comments]
