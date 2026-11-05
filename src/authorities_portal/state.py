"""Process-wide singletons for the authorities dashboard."""

from .thehive import TheHiveClient
from .settings_store import SettingsStore

from .editable_settings import AUTHORITY_EDITABLE_SETTINGS
from .settings import Settings
from .settings import get_settings as _get_settings

settings: Settings | None = None
settings_store: SettingsStore | None = None
thehive_client: TheHiveClient | None = None


def get_settings() -> Settings:
    return settings or _get_settings()


def get_settings_store() -> SettingsStore:
    assert settings_store is not None
    return settings_store


def get_effective_setting(key: str, fallback: str = "") -> str:
    """DB override (set via the Settings page) -> env-loaded Settings attribute -> fallback."""
    s = settings or _get_settings()
    if settings_store is not None:
        value = settings_store.effective(key, s)
        if value not in (None, ""):
            return str(value)
    return fallback


def get_thehive_client() -> TheHiveClient | None:
    return thehive_client


def _parse_bool(value: str | bool) -> bool:
    if isinstance(value, bool):
        return value
    return value.strip().lower() not in ("false", "0", "off", "no", "")


def rebuild_thehive_client() -> None:
    """(Re)create the TheHive client from the effective settings — called at
    startup and again whenever the Settings page changes a TheHive field."""
    global thehive_client

    s = settings or _get_settings()
    store = settings_store
    token = (store.effective("thehive_api_token", s) if store else None) or s.thehive_api_token
    if not token:
        thehive_client = None
        return

    url = (store.effective("thehive_url", s) if store else None) or s.thehive_url
    org = (store.effective("thehive_organization", s) if store else None) or s.thehive_organization
    verify_raw = (store.effective("thehive_verify_tls", s) if store else None)
    verify = _parse_bool(verify_raw) if verify_raw is not None else s.thehive_verify_tls

    thehive_client = TheHiveClient(
        base_url=url,
        api_token=token,
        organization=org,
        verify_tls=verify,
    )


def operators() -> list[tuple[str, str]]:
    """Effective (display_name, thehive_org_login) list, honoring a Settings-page
    override. The second element is a TheHive organisation login (sent as
    X-Organisation), not a tag — see dashboard._load_views()."""
    s = settings or _get_settings()
    raw = get_effective_setting("authority_operators", s.authority_operators)
    pairs: list[tuple[str, str]] = []
    for item in raw.split(","):
        item = item.strip()
        if not item or "=" not in item:
            continue
        name, org = item.split("=", 1)
        name, org = name.strip(), org.strip()
        if name and org:
            pairs.append((name, org))
    return pairs


def refresh_seconds() -> int:
    s = settings or _get_settings()
    try:
        return int(get_effective_setting("authority_refresh_s", str(s.authority_refresh_s)))
    except (TypeError, ValueError):
        return s.authority_refresh_s


__all__ = [
    "AUTHORITY_EDITABLE_SETTINGS",
    "get_settings",
    "get_settings_store",
    "get_effective_setting",
    "get_thehive_client",
    "rebuild_thehive_client",
    "operators",
    "refresh_seconds",
]
