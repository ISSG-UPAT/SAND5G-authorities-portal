"""Keys editable from the Settings page — the shape SettingsStore expects,
passed to SettingsStore(..., editable=AUTHORITY_EDITABLE_SETTINGS)."""

AUTHORITY_EDITABLE_SETTINGS: list[dict] = [
    {
        "key": "thehive_url",
        "label": "TheHive URL",
        "description": "Base URL of TheHive, reachable from this container.",
        "sensitive": False,
        "group": "TheHive",
        "env_alias": "THEHIVE_URL",
        "placeholder": "http://thehive:9000",
    },
    {
        "key": "thehive_api_token",
        "label": "API Token",
        "description": (
            "Bearer token for a DEDICATED authority TheHive user. Using the operator "
            "portal's token here would make authority comments indistinguishable from "
            "portal automation. Write-only."
        ),
        "sensitive": True,
        "group": "TheHive",
        "env_alias": "THEHIVE_API_KEY",
        "placeholder": "",
    },
    {
        "key": "thehive_organization",
        "label": "Organisation",
        "description": "TheHive organisation name (X-Organisation header). Leave blank to use the token's default org.",
        "sensitive": False,
        "group": "TheHive",
        "env_alias": "THEHIVE_ORGANIZATION",
        "placeholder": "",
    },
    {
        "key": "thehive_public_url",
        "label": "Public URL",
        "description": "Public base URL for the \"Open in TheHive\" case links.",
        "sensitive": False,
        "group": "TheHive",
        "env_alias": "THEHIVE_PUBLIC_URL",
        "placeholder": "/hive",
    },
    {
        "key": "thehive_verify_tls",
        "label": "Verify TLS",
        "description": "Set to \"false\" to skip TLS verification for a self-signed TheHive deployment.",
        "sensitive": False,
        "group": "TheHive",
        "env_alias": "THEHIVE_VERIFY_TLS",
        "placeholder": "true",
    },
    {
        "key": "authority_operators",
        "label": "Operators",
        "description": "Comma-separated \"Display Name=TheHive-org-login\" pairs, one per operator shown on the dashboard. This account must be a member of every org listed, or that operator's cases won't show up.",
        "sensitive": False,
        "group": "Dashboard",
        "env_alias": "AUTHORITY_OPERATORS",
        "placeholder": "UPAT=UPAT,WINGS=WINGS,OQ Tech=OQTEC",
    },
    {
        "key": "authority_refresh_s",
        "label": "Refresh interval (s)",
        "description": "How often the dashboard re-polls TheHive for new or updated cases.",
        "sensitive": False,
        "group": "Dashboard",
        "env_alias": "AUTHORITY_REFRESH_S",
        "placeholder": "10",
    },
    {
        "key": "brfb_public_url",
        "label": "BRFB URL",
        "description": "Gateway path to the standalone BRFB tool, embedded as an iframe in \"Broadcast a CVE to IR\".",
        "sensitive": False,
        "group": "Dashboard",
        "env_alias": "BRFB_PUBLIC_URL",
        "placeholder": "/brfb",
    },
]
