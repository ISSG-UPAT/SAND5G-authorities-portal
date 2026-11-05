from authorities_portal.thehive import TheHiveError


def test_get_comments_without_thehive_configured_is_503(client):
    resp = client.get("/cases/c1/comments")
    assert resp.status_code == 503


def test_get_comments_renders_thread(client, fake_thehive):
    fake_thehive.list_comments.return_value = [
        {"_id": "l1", "createdBy": "ncsirt", "date": 1760572800000, "message": "hello"}
    ]
    resp = client.get("/cases/c1/comments")
    assert resp.status_code == 200
    assert "hello" in resp.text
    assert "ncsirt" in resp.text


def test_get_comments_empty_thread_shows_placeholder(client, fake_thehive):
    fake_thehive.list_comments.return_value = []
    resp = client.get("/cases/c1/comments")
    assert resp.status_code == 200
    assert "No comments yet" in resp.text


def test_get_comments_thehive_error_is_shown_inline(client, fake_thehive):
    """Matches every other partial's convention (200 + inline error) rather
    than a 4xx/5xx htmx 2.x's default responseHandling won't swap into the DOM."""
    fake_thehive.list_comments.side_effect = TheHiveError("boom")
    resp = client.get("/cases/c1/comments")
    assert resp.status_code == 200
    assert "boom" in resp.text


def test_get_comments_never_overrides_organization(client, fake_thehive):
    """api@authorities is never actually a member of any operator org — it
    can only reach a case's sub-resources via sharing into its own org, so
    this must always use the client's own default context, regardless of
    which operator the case was discovered under during search."""
    fake_thehive.list_comments.return_value = []
    client.get("/cases/c1/comments")
    fake_thehive.list_comments.assert_awaited_once_with("c1")


def test_post_comment_without_thehive_configured_is_503(client):
    resp = client.post("/cases/c1/comments", data={"message": "hi"})
    assert resp.status_code == 503


def test_post_comment_prefixes_with_authority_username(client, fake_thehive):
    fake_thehive.list_comments.return_value = []
    resp = client.post("/cases/c1/comments", data={"message": "please investigate"})
    assert resp.status_code == 200
    fake_thehive.add_comment.assert_awaited_once_with("c1", "[Authority: authority] please investigate")


def test_post_comment_uses_logged_in_username_when_auth_enabled(client, auth_enabled, fake_thehive):
    client.post("/login", data={"username": "ncsirt", "password": "s3cret"})
    fake_thehive.list_comments.return_value = []
    client.post("/cases/c1/comments", data={"message": "hi"})
    fake_thehive.add_comment.assert_awaited_once_with("c1", "[Authority: ncsirt] hi")


def test_post_comment_never_overrides_organization(client, fake_thehive):
    """Same reasoning as test_get_comments_never_overrides_organization —
    writes must always use the account's own default org context."""
    fake_thehive.list_comments.return_value = []
    client.post("/cases/c1/comments", data={"message": "hi"})
    fake_thehive.add_comment.assert_awaited_once_with("c1", "[Authority: authority] hi")


def test_post_comment_rejects_empty_message(client, fake_thehive):
    fake_thehive.list_comments.return_value = []
    resp = client.post("/cases/c1/comments", data={"message": "   "})
    assert resp.status_code == 200
    assert resp.headers.get("X-Comment-Error") == "1"
    fake_thehive.add_comment.assert_not_called()


def test_post_comment_thehive_error_is_shown_inline_and_keeps_existing_thread(client, fake_thehive):
    fake_thehive.add_comment.side_effect = TheHiveError("case not found")
    fake_thehive.list_comments.return_value = [
        {"_id": "l1", "createdBy": "ncsirt", "date": 1760572800000, "message": "earlier"}
    ]
    resp = client.post("/cases/c1/comments", data={"message": "new one"})
    assert resp.status_code == 200
    assert resp.headers.get("X-Comment-Error") == "1"
    assert "case not found" in resp.text
    assert "earlier" in resp.text


def test_post_comment_truncates_overlong_message(client, fake_thehive):
    fake_thehive.list_comments.return_value = []
    long_message = "x" * 6000
    client.post("/cases/c1/comments", data={"message": long_message})
    sent = fake_thehive.add_comment.call_args.args[1]
    assert len(sent) <= 5000 + len("[Authority: authority] ")
