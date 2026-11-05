from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed configuration for the authorities dashboard."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    authority_port: int = Field(8085, alias="AUTHORITY_PORT")
    authority_data_dir: Path = Field(Path("/data"), alias="AUTHORITY_DATA_DIR")

    # Login and encryption. When all three are set, the dashboard and its
    # settings page require login.
    authority_secret_key: str | None = Field(None, alias="AUTHORITY_SECRET_KEY")
    authority_username: str | None = Field(None, alias="AUTHORITY_USERNAME")
    authority_password: str | None = Field(None, alias="AUTHORITY_PASSWORD")

    # TheHive connection. Use a key for a dedicated TheHive user for this
    # authority — comments are posted with it, so they're attributed to that
    # user rather than to whatever created the cases.
    thehive_url: str = Field("http://thehive:9000", alias="THEHIVE_URL")
    thehive_api_token: str | None = Field(None, alias="THEHIVE_API_KEY")
    thehive_organization: str | None = Field(None, alias="THEHIVE_ORGANIZATION")
    thehive_public_url: str = Field("/hive", alias="THEHIVE_PUBLIC_URL")
    thehive_verify_tls: bool = Field(True, alias="THEHIVE_VERIFY_TLS")

    # URL of a separately-hosted BRFB tool (not included in this repo),
    # embedded as an iframe in the dashboard's "Broadcast a CVE to IR"
    # section. Empty/unset hides that section entirely.
    brfb_public_url: str = Field("", alias="BRFB_PUBLIC_URL")

    # "Display Name=org-login,Display Name=org-login,..." — which operators to
    # show and the TheHive ORGANISATION each one is (filtered via X-Organisation,
    # not a tag — see authorities_portal.dashboard._load_views).
    authority_operators: str = Field(
        "UPAT=UPAT,WINGS=WINGS,OQ Tech=OQTEC", alias="AUTHORITY_OPERATORS"
    )
    # Fallback poll interval; TheHive has no push/webhook to this tool yet.
    authority_refresh_s: int = Field(10, alias="AUTHORITY_REFRESH_S")

    @property
    def db_path(self) -> Path:
        return self.authority_data_dir / "authorities.sqlite"

    @property
    def operators(self) -> list[tuple[str, str]]:
        """Parse AUTHORITY_OPERATORS into [(display_name, thehive_org_login), ...]."""
        pairs: list[tuple[str, str]] = []
        for item in self.authority_operators.split(","):
            item = item.strip()
            if not item or "=" not in item:
                continue
            name, org = item.split("=", 1)
            name, org = name.strip(), org.strip()
            if name and org:
                pairs.append((name, org))
        return pairs


@lru_cache
def get_settings() -> Settings:
    return Settings()
