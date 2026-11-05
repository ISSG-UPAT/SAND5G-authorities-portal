"""Pure functions that turn raw TheHive case dicts into dashboard view-models
(CVE extraction, report categorization, operator/priority grouping), computed
server-side over real TheHive data.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

_CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,}\b", re.IGNORECASE)

_DETECTION_TAGS = {"snort", "suricata", "detection", "ids", "gtp"}
_VULNERABILITY_TAGS = {"spa", "sbom", "openvas", "vulnerability", "snyk", "nikto", "nmap"}


def extract_cves(*texts: str | None) -> list[str]:
    """Every distinct CVE id across the given strings, uppercased, first-seen order."""
    seen: dict[str, None] = {}
    for text in texts:
        if not text:
            continue
        for m in _CVE_RE.findall(text):
            seen.setdefault(m.upper(), None)
    return list(seen.keys())


def categorize(tags: list[str], cves: list[str]) -> str:
    """"detection" | "vulnerability" | "other", same grouping design.html proposed."""
    lower_tags = {t.lower() for t in tags}
    if lower_tags & _VULNERABILITY_TAGS or cves:
        return "vulnerability"
    if lower_tags & _DETECTION_TAGS:
        return "detection"
    return "other"


def case_id(case: dict[str, Any]) -> str:
    return str(case.get("id") or case.get("_id") or "")


def _created_at(case: dict[str, Any]) -> datetime | None:
    ms = case.get("createdAt") or case.get("_createdAt")
    if not ms:
        return None
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=UTC)
    except (TypeError, ValueError, OverflowError):
        return None


def to_view(case: dict[str, Any], operator: str, org: str | None = None) -> dict[str, Any]:
    """Normalize one raw TheHive case into the shape the templates render.

    ``operator`` is resolved by the caller (dashboard._load_views) from which
    TheHive organisation the case was actually fetched under (X-Organisation),
    not derived from tags — see state.operators() / AUTHORITY_OPERATORS.
    ``org`` is that same organisation's actual login (None for the
    "Unassigned" default-context bucket) — kept separately from the display
    name so later per-case calls (posting a comment, listing observables) can
    resend the correct X-Organisation instead of falling back to the client's
    own default org, which may not be able to see/write this case at all.
    """
    tags = [str(t) for t in (case.get("tags") or [])]
    title = str(case.get("title") or "")
    description = str(case.get("description") or "")
    cves = extract_cves(title, description)
    category = categorize(tags, cves)
    status = case.get("status") or case.get("caseStatus") or "Unknown"
    flag = bool(case.get("flag"))

    return {
        "id": case_id(case),
        "number": case.get("caseId") or case.get("number"),
        "title": title,
        "description": description,
        "severity": case.get("severity") or 2,
        "status": status,
        "tlp": case.get("tlp") if case.get("tlp") is not None else 2,
        "pap": case.get("pap") if case.get("pap") is not None else 2,
        "tags": tags,
        "owner": case.get("owner") or "Unassigned",
        "created_at": _created_at(case),
        "operator": operator,
        "org": org,
        "category": category,
        "cves": cves,
        "flag": flag,
        "is_priority": category == "vulnerability" and flag and status not in ("Resolved", "Deleted"),
    }


def filter_cases(
    views: list[dict[str, Any]], *, category: str = "all", operator: str = "all"
) -> list[dict[str, Any]]:
    out = views
    if operator != "all":
        out = [v for v in out if v["operator"] == operator]
    if category != "all":
        out = [v for v in out if v["category"] == category]
    return out


def order_with_priority_first(views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Priority (open, flagged vulnerability) cases first, newest first within each group."""
    priority = [v for v in views if v["is_priority"]]
    rest = [v for v in views if not v["is_priority"]]

    def sort_key(v: dict[str, Any]) -> float:
        dt = v.get("created_at")
        return -dt.timestamp() if dt else 0.0

    priority.sort(key=sort_key)
    rest.sort(key=sort_key)
    return priority + rest


def normalize_comment(raw: dict[str, Any]) -> dict[str, Any]:
    """TheHive 4 task logs and TheHive 5 comments use different field names
    for the same three things — pick whichever is present."""
    return {
        "id": raw.get("id") or raw.get("_id"),
        "author": raw.get("createdBy") or raw.get("owner") or raw.get("createdByUser") or "—",
        "date": raw.get("date") or raw.get("createdAt") or raw.get("_createdAt"),
        "message": raw.get("message") or raw.get("content") or "",
    }


def cve_rollup(views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group every vulnerability case's CVEs, which cases and operators each touches."""
    by_cve: dict[str, dict[str, Any]] = {}
    for v in views:
        if v["category"] != "vulnerability":
            continue
        for cve in v["cves"]:
            entry = by_cve.setdefault(cve, {"cve": cve, "cases": [], "operators": set()})
            entry["cases"].append(v["id"])
            entry["operators"].add(v["operator"])
    result = []
    for cve in sorted(by_cve):
        entry = by_cve[cve]
        entry["operators"] = sorted(entry["operators"])
        result.append(entry)
    return result
