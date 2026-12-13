"""Exercise the demo start page, API and isolation through their normal entry points."""

import json
from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient

from . import api as demo_api
from .api import create_app
from .fixtures import BUNDLES

ASSESS = "/api/demo/assessment"
NOTICE = "rail-operations"
PROFILE = {
    "notice": NOTICE,
    "edition": "compare",
    "age": 31,
    "category": "OPEN",
    "qualification": "mechanical",
    "award": "by-cutoff",
}


@pytest.fixture
def client():
    with TestClient(create_app(), base_url="http://127.0.0.1") as api:
        yield api


def test_only_allowlisted_ui_assets_and_security_headers(client):
    page = client.get("/")
    assert page.status_code == 200 and 'id="workspace"' in page.text
    assert page.headers["cache-control"] == "no-store"
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["x-frame-options"] == "DENY"
    assert "script-src 'self'" in page.headers["content-security-policy"]
    assert client.get("/assets/app.js").headers["content-type"].startswith("application/javascript")
    assert client.get("/assets/styles.css").status_code == 200
    for path in ("/assets/fixtures.py", "/data/raw/phase3a/alp-original.pdf", "/openapi.json"):
        assert client.get(path).status_code == 404


def test_catalog_and_citations_are_fictional_and_scoped(client):
    body = client.get("/api/demo/catalog").json()
    assert body["mode"] == "SYNTHETIC"
    assert {row["availability"] for row in body["notices"]} == {"OPEN", "CLOSED", "BEFORE_OPEN"}
    assert all(row["mode"] == "SYNTHETIC" for row in body["notices"])
    checked = set()
    for notice in body["notices"]:
        for id_ in notice["citations"]:
            assert id_ not in checked
            checked.add(id_)
            row = client.get(f"/api/demo/sources/{id_}").json()
            assert row["id"] == id_ and row["mode"] == "SYNTHETIC"
            assert row["notice"] == notice["id"]
            assert all(row[key] == value for key, value in notice["citation_refs"][id_].items())
            assert row["document_id"].startswith(notice["id"] + "-")
            assert row["page"] >= 1 and row["locator"].startswith("§")
            assert "source_url" not in row and "sha256" not in row
    assert client.get("/api/demo/sources/rrb-alp-2024-notice").status_code == 404
    assert client.get("/api/demo/sources/missing").status_code == 404
    assert (
        client.get("/api/demo/sources/rail-operations-qualification").json()["edition"]
        == "original"
    )
    assert client.get("/api/demo/sources/rail-operations-age-rev").json()["edition"] == "revision"


def test_compare_age_only_with_no_final_verdict(client):
    before_response = client.post(ASSESS, json=PROFILE)
    data = before_response.json()
    assert before_response.status_code == 200
    assert data["decision"] == "NEEDS_VERIFICATION"
    assert data["mode"] == "SYNTHETIC" and data["production_authorized"] is False
    before, after = data["versions"]
    assert [before["edition"], after["edition"]] == ["original", "revision"]
    assert before["availability"] == after["availability"] == "OPEN"
    assert before["checks"][0]["outcome"] == "FAIL"
    assert after["checks"][0]["outcome"] == "PASS"
    assert before["checks"][0]["citations"] == ["rail-operations-age"]
    assert after["checks"][0]["citations"] == ["rail-operations-age-rev"]
    assert before["checks"][1:] == after["checks"][1:]
    assert after["checks"][-1]["outcome"] == "UNKNOWN"
    assert client.post(ASSESS, json=PROFILE).json() == data


@pytest.mark.parametrize(
    ("edits", "check", "outcome"),
    [
        ({"age": 18}, 0, "PASS"),
        ({"age": 17}, 0, "FAIL"),
        ({"age": 33, "category": "RESERVED"}, 0, "PASS"),
        ({"age": 33, "category": "RESERVED_OPEN"}, 0, "FAIL"),
        ({"age": None}, 0, "UNKNOWN"),
        ({"category": None}, 0, "UNKNOWN"),
        ({"qualification": "electrical"}, 1, "FAIL"),
        ({"award": "after-cutoff"}, 1, "FAIL"),
        ({"award": None}, 1, "UNKNOWN"),
    ],
)
def test_scoped_boundaries_and_incomplete_inputs(client, edits, check, outcome):
    data = client.post(ASSESS, json=PROFILE | {"edition": "original"} | edits).json()
    assert data["versions"][0]["checks"][check]["outcome"] == outcome
    assert data["decision"] == "NEEDS_VERIFICATION"


@pytest.mark.parametrize(
    ("payload", "status"),
    [
        ({"cardholder_name": "unprocessed-private-marker"}, 422),
        ({"manifest": {"coverage_complete": True}}, 422),
        ({"production_authorized": True}, 422),
        ({"notice": "rrb-cen-01-2024"}, 422),
        ({"notice": "infrastructure", "edition": "revision"}, 404),
        ({"age": "31"}, 422),
        ({"age": 41}, 422),
        ({"qualification": None, "award": "by-cutoff"}, 422),
    ],
)
def test_direct_calls_cannot_import_manifests_or_echo_private_input(client, payload, status):
    response = client.post(ASSESS, json=PROFILE | payload)
    assert response.status_code == status
    assert "unprocessed-private-marker" not in response.text
    assert response.headers["cache-control"] == "no-store"


def test_media_request_size_and_local_origin(client):
    assert (
        client.post(ASSESS, content="{}", headers={"Content-Type": "text/plain"}).status_code == 415
    )
    assert (
        client.post(
            ASSESS, content=b" " * 3_000, headers={"Content-Type": "application/json"}
        ).status_code
        == 413
    )
    assert (
        client.post(ASSESS, json=PROFILE, headers={"Origin": "http://other.invalid"}).status_code
        == 403
    )
    assert client.get("/api/demo/catalog", headers={"Host": "other.invalid"}).status_code == 400


def test_duplicate_json_members_and_unexpected_errors_fail_safely(client, monkeypatch, caplog):
    repeated = json.dumps(PROFILE).replace('"age": 31', '"age": 31, "age": 30')
    assert (
        client.post(
            ASSESS, content=repeated, headers={"Content-Type": "application/json"}
        ).status_code
        == 422
    )

    def fault(profile):
        raise ValueError("internal-input-marker")

    monkeypatch.setattr(demo_api, "evaluate_demo", fault)
    response = client.post(ASSESS, json=PROFILE)
    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert "internal-input-marker" not in response.text + caplog.text


@pytest.mark.parametrize(
    ("notice", "edition", "age", "category", "expected"),
    [
        ("infrastructure", "original", 32, "OPEN", "PASS"),
        ("infrastructure", "original", 33, "OPEN", "FAIL"),
        (NOTICE, "revision", 36, "RESERVED", "PASS"),
        (NOTICE, "revision", 37, "RESERVED", "FAIL"),
    ],
)
def test_each_closed_age_boundary_is_selectable(client, notice, edition, age, category, expected):
    body = PROFILE | {"notice": notice, "edition": edition, "age": age, "category": category}
    response = client.post(ASSESS, json=body)
    assert response.status_code == 200
    assert response.json()["versions"][0]["checks"][0]["outcome"] == expected


def test_approval_desk_cannot_write_with_or_without_credentials(client):
    status = client.get("/api/demo/approval").json()
    assert status["approval_enabled"] is False and status["approved"] == 0
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        response = client.request(
            method, "/api/demo/approval", headers={"Authorization": "Bearer control"}
        )
        assert response.status_code == 405
    assert client.post("/api/demo/approval/activate", json={"approved": True}).status_code == 404
    assert client.get("/api/demo/verification").json()["production"] == "NO-GO"


def test_demo_fails_closed_on_complete_coverage(client, monkeypatch):
    original = BUNDLES[NOTICE]["original"]
    edited = original.model_copy(
        update={
            "rules": original.rules.model_copy(
                update={"coverage_complete": True, "coverage_gaps": ()}
            ),
        }
    )
    monkeypatch.setitem(BUNDLES[NOTICE], "original", edited)
    pins = dict(demo_api.FIXTURE_PINS)
    pins[(NOTICE, "original")] = demo_api.bundle_digest(edited)
    monkeypatch.setattr(demo_api, "FIXTURE_PINS", pins)
    response = client.post(ASSESS, json=PROFILE | {"edition": "original"})
    assert response.status_code == 503
    assert "NEEDS_VERIFICATION" not in response.text


@pytest.mark.parametrize(
    "change", ["future-source", "same-day-source", "undated-source", "cross-scope", "excerpt"]
)
def test_modified_demo_fixtures_are_withheld_on_every_surface(client, monkeypatch, change):
    original = BUNDLES[NOTICE]["original"]
    if change in {"future-source", "same-day-source", "undated-source"}:
        changed_day = {
            "future-source": date(2026, 6, 19),
            "same-day-source": date(2026, 6, 18),
            "undated-source": None,
        }[change]
        doc = original.documents[0].model_copy(update={"publication_date": changed_day})
        changed = original.model_copy(update={"documents": (doc,)})
        # Exercise the publication guard independently of the content digest.
        pins = dict(demo_api.FIXTURE_PINS)
        pins[(NOTICE, "original")] = demo_api.bundle_digest(changed)
        monkeypatch.setattr(demo_api, "FIXTURE_PINS", pins)
    elif change == "cross-scope":
        changed = BUNDLES["infrastructure"]["original"]
    else:
        citations = tuple(
            citation.model_copy(update={"excerpt": "modified-source-marker"})
            if citation.id == f"{NOTICE}-age"
            else citation
            for citation in original.citations
        )
        changed = original.model_copy(update={"citations": citations})
    monkeypatch.setitem(BUNDLES[NOTICE], "original", changed)
    responses = [
        client.post(ASSESS, json=PROFILE | {"edition": "original"}),
        client.get("/api/demo/catalog"),
        client.get("/api/demo/sources/rail-operations-age"),
    ]
    assert all(response.status_code == 503 for response in responses)
    assert all("modified-source-marker" not in response.text for response in responses)


def test_demo_rejects_definitive_result_even_if_evaluator_misbehaves(client, monkeypatch):
    from niyuktilens.models import Decision

    evaluate = demo_api.evaluate

    def incorrect(*args, **kwargs):
        return evaluate(*args, **kwargs).model_copy(update={"decision": Decision.ELIGIBLE})

    monkeypatch.setattr(demo_api, "evaluate", incorrect)
    response = client.post(ASSESS, json=PROFILE)
    assert response.status_code == 503
    assert "ELIGIBLE" not in response.text


def test_citation_id_conflict_is_blocked_even_with_a_matching_fixture_pin(client, monkeypatch):
    revision = BUNDLES[NOTICE]["revision"]
    data = revision.model_dump(mode="json")
    rule_citation = next(
        item for item in data["citations"] if item["id"].endswith("-qualification")
    )
    amendment = data["documents"][-1]
    rule_citation.update(document_id=amendment["id"], document_version=amendment["version"], page=1)
    changed = type(revision).model_validate(data)
    monkeypatch.setitem(BUNDLES[NOTICE], "revision", changed)
    pins = dict(demo_api.FIXTURE_PINS)
    pins[(NOTICE, "revision")] = demo_api.bundle_digest(changed)
    monkeypatch.setattr(demo_api, "FIXTURE_PINS", pins)
    assert client.get("/api/demo/catalog").status_code == 503
    assert client.get("/api/demo/sources/rail-operations-qualification").status_code == 503
    assert client.post(ASSESS, json=PROFILE).status_code == 503


@pytest.mark.parametrize("publish_day", [18, 19])
def test_future_or_same_day_edition_is_blocked_even_when_source_matches(
    client, monkeypatch, publish_day
):
    issued = date(2026, 6, publish_day)
    notice_id = "infrastructure"
    notice = demo_api.NOTICES_BY_ID[notice_id]
    monkeypatch.setitem(demo_api.NOTICES_BY_ID, notice_id, replace(notice, issued=issued))
    original = BUNDLES[notice_id]["original"]
    document = original.documents[0].model_copy(
        update={"publication_date": issued, "reviewed_on": issued}
    )
    changed = original.model_copy(update={"documents": (document,)})
    monkeypatch.setitem(BUNDLES[notice_id], "original", changed)
    pins = dict(demo_api.FIXTURE_PINS)
    pins[(notice_id, "original")] = demo_api.bundle_digest(changed)
    monkeypatch.setattr(demo_api, "FIXTURE_PINS", pins)
    assert client.get("/api/demo/catalog").status_code == 503
    assert client.get(f"/api/demo/sources/{notice_id}-age").status_code == 503
    response = client.post(ASSESS, json={"notice": notice_id, "edition": "original"})
    assert response.status_code == 503
