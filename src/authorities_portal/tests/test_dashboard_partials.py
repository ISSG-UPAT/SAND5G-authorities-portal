from authorities_portal.thehive import TheHiveError

from authorities_portal.dashboard import _load_views, _parse_date_boundary

_CASES = [
    {
        "_id": "a1",
        "caseId": 101,
        "title": "SBOM watch flags backdoor (CVE-2024-3094)",
        "description": "",
        "severity": 4,
        "status": "Open",
        "tlp": 2,
        "pap": 1,
        "tags": ["sand5g", "spa"],
        "owner": "L3 Analyst",
        "flag": True,
        "createdAt": 1760572800000,
    },
    {
        "_id": "a2",
        "caseId": 201,
        "title": "Snort blocks ping",
        "description": "",
        "severity": 2,
        "status": "Open",
        "tlp": 1,
        "pap": 1,
        "tags": ["snort"],
        "owner": "WINGS SOC",
        "flag": False,
        "createdAt": 1760486400000,
    },
]


def test_partial_cases_not_configured(client):
    resp = client.get("/partials/cases")
    assert resp.status_code == 200
    assert "not configured" in resp.text


def test_partial_cases_renders_matches_and_priority_banner(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    resp = client.get("/partials/cases")
    assert resp.status_code == 200
    assert "2 MATCHING" in resp.text
    assert "OPEN FINDING" in resp.text
    assert "CASE 101" in resp.text
    assert "CASE 201" in resp.text


def test_partial_cases_filters_by_category(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    resp = client.get("/partials/cases", params={"category": "detection"})
    assert resp.status_code == 200
    assert "1 MATCHING" in resp.text
    assert "CASE 201" in resp.text
    assert "CASE 101" not in resp.text


def test_partial_cases_filters_by_operator_via_thehive_organization(client, fake_thehive):
    fake_thehive.search_cases.return_value = [_CASES[0]]
    resp = client.get("/partials/cases", params={"operator": "UPAT"})
    assert resp.status_code == 200
    assert fake_thehive.search_cases.call_count == 1
    call = fake_thehive.search_cases.call_args
    assert call.args[0] is None
    assert call.kwargs["organization"] == "UPAT"


async def test_load_views_unknown_operator_returns_empty_without_querying(fake_thehive):
    views = await _load_views("Nonexistent Operator")
    assert views == []
    fake_thehive.search_cases.assert_not_called()


async def test_load_views_all_labels_each_case_by_the_org_that_returned_it(fake_thehive):
    def fake_search(query=None, range_="0-200", sort="-createdAt", organization=None):
        if organization == "UPAT":
            return [_CASES[0]]
        if organization == "WINGS":
            return [_CASES[1]]
        if organization == "OQTEC":
            return []
        return []  # the final default-context (no X-Organisation) fetch

    fake_thehive.search_cases.side_effect = fake_search
    views = await _load_views("all")
    by_id = {v["id"]: v["operator"] for v in views}
    assert by_id == {"a1": "UPAT", "a2": "WINGS"}
    org_by_id = {v["id"]: v["org"] for v in views}
    assert org_by_id == {"a1": "UPAT", "a2": "WINGS"}


async def test_load_views_all_dedupes_a_case_shared_with_multiple_orgs(fake_thehive):
    def fake_search(query=None, range_="0-200", sort="-createdAt", organization=None):
        if organization in ("UPAT", "WINGS"):
            return [_CASES[0]]  # shared with both
        return []

    fake_thehive.search_cases.side_effect = fake_search
    views = await _load_views("all")
    assert len(views) == 1
    assert views[0]["operator"] == "UPAT"  # first org in configuration order wins


async def test_load_views_all_labels_unshared_case_unassigned(fake_thehive):
    def fake_search(query=None, range_="0-200", sort="-createdAt", organization=None):
        if organization is None:
            return [_CASES[0]]  # only visible in the account's own default context
        return []

    fake_thehive.search_cases.side_effect = fake_search
    views = await _load_views("all")
    assert len(views) == 1
    assert views[0]["operator"] == "Unassigned"
    assert views[0]["org"] is None


async def test_load_views_all_tolerates_one_org_being_unreachable(fake_thehive):
    def fake_search(query=None, range_="0-200", sort="-createdAt", organization=None):
        if organization == "WINGS":
            raise TheHiveError("account not a member of WINGS yet")
        if organization == "UPAT":
            return [_CASES[0]]
        return []

    fake_thehive.search_cases.side_effect = fake_search
    views = await _load_views("all")
    assert [v["id"] for v in views] == ["a1"]


async def test_load_views_all_tolerates_default_context_fetch_failing(fake_thehive):
    """The real bug this guards: a misconfigured/absent THEHIVE_ORGANIZATION
    makes only the final catch-all (no X-Organisation) fetch 404, while every
    per-operator fetch succeeds fine (each sets its own organization override,
    independent of that setting) - the dashboard should still show operator
    cases instead of blanking entirely on that one unrelated failure."""

    def fake_search(query=None, range_="0-200", sort="-createdAt", organization=None):
        if organization is None:
            raise TheHiveError('TheHive resource not found (404): "Organisation not found"')
        if organization == "UPAT":
            return [_CASES[0]]
        return []

    fake_thehive.search_cases.side_effect = fake_search
    views = await _load_views("all")
    assert [v["id"] for v in views] == ["a1"]


async def test_load_views_all_raises_when_every_fetch_fails(fake_thehive):
    fake_thehive.search_cases.side_effect = TheHiveError("thehive unreachable")
    try:
        await _load_views("all")
        assert False, "expected TheHiveError"
    except TheHiveError as exc:
        assert "unreachable" in str(exc)


def test_partial_cases_thehive_error_is_shown_inline(client, fake_thehive):
    fake_thehive.search_cases.side_effect = TheHiveError("unreachable")
    resp = client.get("/partials/cases")
    assert resp.status_code == 200
    assert "unreachable" in resp.text


def test_parse_date_boundary_start_and_end_of_day():
    assert _parse_date_boundary("2026-10-16", end_of_day=False) == 1792108800000
    assert _parse_date_boundary("2026-10-16", end_of_day=True) == 1792195199999


def test_parse_date_boundary_empty_or_invalid_is_none():
    assert _parse_date_boundary("", end_of_day=False) is None
    assert _parse_date_boundary(None, end_of_day=False) is None
    assert _parse_date_boundary("not-a-date", end_of_day=False) is None


def test_partial_cases_filters_by_date_range(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    resp = client.get("/partials/cases", params={"since": "2026-10-16", "until": "2026-10-16"})
    assert resp.status_code == 200
    query = fake_thehive.search_cases.call_args.args[0]
    assert query == {
        "_and": [
            {"_gte": {"_field": "_createdAt", "_value": 1792108800000}},
            {"_lte": {"_field": "_createdAt", "_value": 1792195199999}},
        ]
    }


def test_partial_cases_invalid_date_is_ignored(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    resp = client.get("/partials/cases", params={"since": "not-a-date"})
    assert resp.status_code == 200
    assert fake_thehive.search_cases.call_args.args[0] is None


def test_partial_cases_sets_content_hash_header(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    resp = client.get("/partials/cases")
    assert resp.status_code == 200
    assert resp.headers.get("X-Content-Hash")


def test_partial_cases_content_hash_stable_for_identical_content(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    first = client.get("/partials/cases")
    second = client.get("/partials/cases")
    assert first.headers["X-Content-Hash"] == second.headers["X-Content-Hash"]


def test_partial_cves_rolls_up_across_cases(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    resp = client.get("/partials/cves")
    assert resp.status_code == 200
    assert "CVE-2024-3094" in resp.text


def test_partial_cves_paginates(client, fake_thehive):
    many_cases = [
        {
            "_id": f"c{i}",
            "caseId": i,
            "title": f"Finding (CVE-2024-{1000 + i})",
            "description": "",
            "severity": 2,
            "status": "Open",
            "tags": ["spa"],
            "flag": False,
            "createdAt": 1760572800000,
        }
        for i in range(25)
    ]
    fake_thehive.search_cases.return_value = many_cases

    first_page = client.get("/partials/cves")
    assert first_page.status_code == 200
    assert "Page 1 of 2" in first_page.text
    assert "CVE-2024-1000" in first_page.text
    assert "CVE-2024-1024" not in first_page.text

    second_page = client.get("/partials/cves", params={"cve_page": 2})
    assert second_page.status_code == 200
    assert "Page 2 of 2" in second_page.text
    assert "CVE-2024-1024" in second_page.text
    assert "CVE-2024-1000" not in second_page.text


def test_partial_cves_clamps_out_of_range_page(client, fake_thehive):
    fake_thehive.search_cases.return_value = _CASES
    resp = client.get("/partials/cves", params={"cve_page": 999})
    assert resp.status_code == 200
    assert "Page 1 of 1" in resp.text


def test_partial_reports_lists_observables_per_case(client, fake_thehive):
    fake_thehive.search_cases.return_value = [_CASES[0]]
    fake_thehive.list_observables.return_value = [{"dataType": "file", "data": "sbom.cdx.json"}]
    resp = client.get("/partials/reports")
    assert resp.status_code == 200
    assert "sbom.cdx.json" in resp.text
    # Never overrides organization — the account was never made a member of
    # any operator org, so it can only reach case sub-resources via sharing
    # into its own org, regardless of which operator org found it in search.
    fake_thehive.list_observables.assert_awaited_once_with("a1")
