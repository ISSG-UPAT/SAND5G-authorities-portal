from authorities_portal import state


def test_settings_page_loads_when_auth_not_configured(client):
    resp = client.get("/settings-page")
    assert resp.status_code == 200
    assert "TheHive URL" in resp.text


def test_settings_page_requires_login_when_auth_configured(client, auth_enabled):
    resp = client.get("/settings-page")
    assert resp.status_code == 303


def test_update_settings_persists_and_rebuilds_thehive_client(client):
    assert state.get_thehive_client() is None

    resp = client.post(
        "/settings/update",
        data={"thehive_url": "http://thehive:9000", "thehive_api_token": "tok-123"},
    )
    assert resp.status_code == 303

    store = state.get_settings_store()
    assert store.get("thehive_url") == "http://thehive:9000"
    assert store.get("thehive_api_token") == "tok-123"

    built = state.get_thehive_client()
    assert built is not None
    assert built.base_url == "http://thehive:9000"
    assert built.api_token == "tok-123"


def test_sensitive_values_are_write_only_never_shown_back(client):
    client.post("/settings/update", data={"thehive_api_token": "tok-123"})
    resp = client.get("/settings-page")
    assert "tok-123" not in resp.text


def test_test_connection_reports_not_configured_without_client(client):
    resp = client.post("/settings/test-connection")
    assert resp.status_code == 200
    assert "not configured" in resp.text


def test_test_connection_reports_success(client, fake_thehive):
    fake_thehive.get_current_user.return_value = {"login": "ncsirt@thehive.local"}
    fake_thehive.major_version.return_value = 4
    resp = client.post("/settings/test-connection")
    assert resp.status_code == 200
    assert "ncsirt@thehive.local" in resp.text


def test_test_connection_reports_thehive_error(client, fake_thehive):
    from authorities_portal.thehive import TheHiveAuthError

    fake_thehive.get_current_user.side_effect = TheHiveAuthError("bad token")
    resp = client.post("/settings/test-connection")
    assert resp.status_code == 200
    assert "bad token" in resp.text
