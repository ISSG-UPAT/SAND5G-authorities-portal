def test_dashboard_open_when_auth_not_configured(client):
    resp = client.get("/")
    assert resp.status_code == 200


def test_dashboard_hides_brfb_section_when_not_configured(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "<iframe" not in resp.text
    assert ">BRFB<" not in resp.text


def test_dashboard_embeds_brfb_iframe_when_configured(client):
    from authorities_portal import state

    state.settings = state.Settings(
        authority_data_dir=state.settings.authority_data_dir,
        brfb_public_url="/brfb",
    )
    resp = client.get("/")
    assert resp.status_code == 200
    assert '<iframe src="/brfb"' in resp.text


def test_dashboard_redirects_to_login_without_cookie(client, auth_enabled):
    resp = client.get("/")
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/login?next=")


def test_login_rejects_bad_password(client, auth_enabled):
    resp = client.post("/login", data={"username": "ncsirt", "password": "wrong"})
    assert resp.status_code == 401


def test_login_accepts_correct_password_and_sets_cookie(client, auth_enabled):
    resp = client.post("/login", data={"username": "ncsirt", "password": "s3cret"})
    assert resp.status_code == 303
    assert "authority_session" in resp.cookies


def test_login_then_dashboard_succeeds_with_cookie(client, auth_enabled):
    client.post("/login", data={"username": "ncsirt", "password": "s3cret"})
    resp = client.get("/")
    assert resp.status_code == 200


def test_next_is_sanitized_to_relative_path_on_login_page(client, auth_enabled):
    resp = client.get("/login", params={"next": "http://evil.example/steal"})
    assert resp.status_code == 200
    assert "http://evil.example" not in resp.text


def test_next_is_sanitized_on_successful_login_redirect(client, auth_enabled):
    resp = client.post(
        "/login",
        data={"username": "ncsirt", "password": "s3cret", "next": "//evil.example/steal"},
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"


def test_logout_clears_cookie(client, auth_enabled):
    client.post("/login", data={"username": "ncsirt", "password": "s3cret"})
    resp = client.post("/logout")
    assert resp.status_code == 303
    assert resp.headers["location"] == "/login"
