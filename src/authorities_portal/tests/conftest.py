"""Shared test scaffolding.

The real app wires everything up in app.py's lifespan (reads env-backed
Settings, opens a SQLite-backed SettingsStore, builds a TheHiveClient). Tests
bypass that: they set authorities_portal.state.* directly and use TestClient
without the `with` context manager, so lifespan never runs and never
overwrites what the test set up.
"""
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from authorities_portal.db import Database
from authorities_portal.settings_store import SettingsStore

from authorities_portal import state
from authorities_portal.app import app
from authorities_portal.editable_settings import AUTHORITY_EDITABLE_SETTINGS
from authorities_portal.settings import Settings


@pytest.fixture
def client():
    return TestClient(app, follow_redirects=False)


@pytest.fixture(autouse=True)
def reset_state(tmp_path):
    """Give every test its own Settings + SettingsStore, isolated from disk/env."""
    state.settings = Settings(authority_data_dir=tmp_path)
    db = Database(tmp_path / "authorities.sqlite")
    state.settings_store = SettingsStore(db, secret_key=None, editable=AUTHORITY_EDITABLE_SETTINGS)
    state.thehive_client = None
    yield
    state.settings = None
    state.settings_store = None
    state.thehive_client = None


@pytest.fixture
def auth_enabled():
    state.settings = Settings(
        authority_data_dir=state.settings.authority_data_dir,
        authority_secret_key="test-secret-key",
        authority_username="ncsirt",
        authority_password="s3cret",
    )
    return state.settings


@pytest.fixture
def fake_thehive():
    """An AsyncMock standing in for TheHiveClient, installed as the active client."""
    client = AsyncMock()
    client.organization = "sand5g"
    state.thehive_client = client
    return client
