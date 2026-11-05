"""Single shared Jinja2Templates instance + the filters the dashboard templates use."""
import re
from pathlib import Path

from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=Path(__file__).resolve().parent / "templates")

_SEV_LABEL = {1: "Low", 2: "Medium", 3: "High", 4: "Critical"}
_TLP_LABEL = {0: "TLP:WHITE", 1: "TLP:GREEN", 2: "TLP:AMBER", 3: "TLP:RED"}


def sev_label(n) -> str:
    return _SEV_LABEL.get(n, str(n) if n is not None else "—")


def tlp_label(n) -> str:
    return _TLP_LABEL.get(n, str(n) if n is not None else "—")


def status_class(status: str) -> str:
    if status == "Resolved":
        return "st-resolved"
    if status in ("Deleted",):
        return "st-other"
    return "st-open"


def fmt_date(dt) -> str:
    if dt is None:
        return "—"
    return dt.strftime("%Y-%m-%d %H:%M")


_DOM_ID_UNSAFE_RE = re.compile(r"[^A-Za-z0-9_-]")


def dom_id(value) -> str:
    """Sanitize a TheHive case id for safe use as a literal CSS id selector.

    TheHive 4's raw case ids are tilde-prefixed (e.g. "~43905128"); "~" is a
    CSS sibling-combinator character, so an unescaped "#comments-~43905128"
    selector string is a SyntaxError in querySelectorAll — breaking every
    htmx hx-target/id pairing built from a raw case id. Apply this filter
    everywhere a case id becomes part of an #id selector (never needed for
    the id used in a URL path, which has no such restriction).
    """
    return _DOM_ID_UNSAFE_RE.sub("_", str(value))


def fmt_epoch(ms) -> str:
    """Format a TheHive epoch-milliseconds timestamp (comment/log 'date' or 'createdAt')."""
    if not ms:
        return "—"
    try:
        from datetime import UTC, datetime

        return datetime.fromtimestamp(int(ms) / 1000, tz=UTC).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError):
        return "—"


templates.env.filters["sev_label"] = sev_label
templates.env.filters["tlp_label"] = tlp_label
templates.env.filters["status_class"] = status_class
templates.env.filters["fmt_date"] = fmt_date
templates.env.filters["fmt_epoch"] = fmt_epoch
templates.env.filters["dom_id"] = dom_id
