from authorities_portal import aggregate


def test_extract_cves_dedupes_and_uppercases():
    cves = aggregate.extract_cves("Flags cve-2024-3094 in title", "mentions CVE-2024-3094 again and CVE-2025-7783")
    assert cves == ["CVE-2024-3094", "CVE-2025-7783"]


def test_extract_cves_ignores_none_and_empty():
    assert aggregate.extract_cves(None, "", "no cve here") == []


def test_categorize_vulnerability_by_tag():
    assert aggregate.categorize(["sand5g", "spa", "sbom"], []) == "vulnerability"


def test_categorize_vulnerability_by_cve_even_without_tag():
    assert aggregate.categorize(["sand5g"], ["CVE-2024-3094"]) == "vulnerability"


def test_categorize_detection_by_tag():
    assert aggregate.categorize(["snort", "uc1"], []) == "detection"


def test_categorize_other_when_no_match():
    assert aggregate.categorize(["sand5g", "uc5"], []) == "other"


def _case(**overrides):
    base = {
        "_id": "c1",
        "caseId": 101,
        "title": "Automated SBOM watch flags xz-utils backdoor (CVE-2024-3094)",
        "description": "desc",
        "severity": 4,
        "status": "Open",
        "tlp": 2,
        "pap": 1,
        "tags": ["sand5g", "spa", "sbom"],
        "owner": "L3 Analyst",
        "flag": True,
        "createdAt": 1760572800000,
    }
    base.update(overrides)
    return base


def test_to_view_normalizes_case_and_flags_priority():
    view = aggregate.to_view(_case(), "UPAT", "UPAT")
    assert view["id"] == "c1"
    assert view["number"] == 101
    assert view["operator"] == "UPAT"
    assert view["org"] == "UPAT"
    assert view["category"] == "vulnerability"
    assert view["cves"] == ["CVE-2024-3094"]
    assert view["is_priority"] is True


def test_to_view_org_defaults_to_none_for_unassigned():
    view = aggregate.to_view(_case(), "Unassigned")
    assert view["org"] is None


def test_to_view_not_priority_when_resolved():
    view = aggregate.to_view(_case(status="Resolved"), "UPAT")
    assert view["is_priority"] is False


def test_to_view_not_priority_when_not_flagged():
    view = aggregate.to_view(_case(flag=False), "UPAT")
    assert view["is_priority"] is False


def test_filter_cases_by_category_and_operator():
    views = [
        aggregate.to_view(_case(_id="a", tags=["spa"]), "UPAT"),
        aggregate.to_view(_case(_id="b", tags=["snort"], title="t", description=""), "WINGS"),
    ]
    assert [v["id"] for v in aggregate.filter_cases(views, operator="WINGS")] == ["b"]
    assert [v["id"] for v in aggregate.filter_cases(views, category="detection")] == ["b"]


def test_order_with_priority_first():
    priority = aggregate.to_view(_case(_id="p", flag=True, status="Open"), "UPAT")
    regular = aggregate.to_view(_case(_id="r", flag=False), "UPAT")
    ordered = aggregate.order_with_priority_first([regular, priority])
    assert [v["id"] for v in ordered] == ["p", "r"]


def test_cve_rollup_groups_by_cve_across_operators():
    a = aggregate.to_view(_case(_id="a", tags=["spa"]), "UPAT")
    b = aggregate.to_view(_case(_id="b", tags=["spa"], title="also hits CVE-2024-3094"), "WINGS")
    rollup = aggregate.cve_rollup([a, b])
    assert len(rollup) == 1
    assert rollup[0]["cve"] == "CVE-2024-3094"
    assert sorted(rollup[0]["cases"]) == ["a", "b"]
    assert rollup[0]["operators"] == ["UPAT", "WINGS"]


def test_normalize_comment_handles_thehive4_task_log_shape():
    raw = {"_id": "l1", "createdBy": "ncsirt@authority", "date": 1760572800000, "message": "hi"}
    norm = aggregate.normalize_comment(raw)
    assert norm == {"id": "l1", "author": "ncsirt@authority", "date": 1760572800000, "message": "hi"}


def test_normalize_comment_handles_thehive5_comment_shape():
    raw = {"id": "cm1", "createdBy": "ncsirt@authority", "createdAt": 1760572800000, "message": "hi"}
    norm = aggregate.normalize_comment(raw)
    assert norm["id"] == "cm1"
    assert norm["date"] == 1760572800000
