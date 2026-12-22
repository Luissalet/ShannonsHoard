"""The family request is a read of one saved title within the app's fixed scope."""
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient

from shannon import examples, service
from shannon.app import app
from shannon.hoard_link import fam_related


@pytest.fixture
def family_app(monkeypatch, tmp_path):
    monkeypatch.setenv("SHANNON_DATA", str(tmp_path))
    fam_related.forget()
    with TestClient(app) as client:
        yield client
    fam_related.forget()


def save_record(name="Invented thermistor prototype", *, private=False):
    design = examples.get()
    design.update(name=name, private=private, internal_note="Unpublished resistor measurements")
    return service.check(design)["record_id"]


def test_recall_uses_only_the_saved_title_and_fixed_scope(family_app, monkeypatch):
    record = save_record()
    calls = []

    def recall(query, **options):
        calls.append((query, options))
        synthetic_scope = {"sphere": "personal"}
        return {"ok": True, "result": {"hits": [
            {"uri": "hoard://another/document/synthetic", "title": "<b>Synthetic document</b>",
             "scope": synthetic_scope, "locator": "section:bench notes"},
            {"uri": f"hoard://shannon/record/{record}", "title": "Self", "scope": synthetic_scope},
            {"uri": "https://example.invalid/synthetic", "by_app": "another", "scope": synthetic_scope},
            {"uri": "hoard://another/document/wrong-scope", "scope": {"sphere": "work"}},
        ]}}

    monkeypatch.setattr(fam_related._know, "recall", recall)
    monkeypatch.setattr(fam_related, "_apps", lambda _: {
        "another": {"name": "<b>Another app</b>", "url": "https://example.invalid"},
    })
    path = f"/api/records/{record}/related"
    response = family_app.get(path, params={
        "title": "Forged title", "text": "Forged content", "scope": "work", "limit": 20,
    })
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert [item["title"] for item in body["items"]] == ["<b>Synthetic document</b>"]
    assert urlsplit(body["items"][0]["uri"]).fragment == "section%3Abench%20notes"
    assert body["apps"] == [{"app": "another", "name": "<b>Another app</b>"}]
    assert calls == [("Invented thermistor prototype", {
        "scope": {"sphere": "personal"}, "limit": 14, "granularity": "passage",
        "per_document": 1, "timeout_s": 12.0,
    })]
    assert family_app.get(path).json()["items"] == body["items"]
    assert len(calls) == 1


def test_private_missing_or_undistinctive_record_never_queries_memory(family_app, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("the central memory was asked")

    monkeypatch.setattr(fam_related._know, "recall", unexpected)
    private = save_record(private=True)
    vague = save_record("Test")
    for record in (private, "missing"):
        answer = family_app.get(f"/api/records/{record}/related", params={"title": "Forged title"}).json()
        assert answer["reason"] == "declined"
    assert family_app.get(f"/api/records/{private}").json()["private"] is True
    assert family_app.get(f"/api/records/{vague}/related").json()["items"] == []
    assert family_app.get("/api/family/related", params={"title": "Forged title"}).json()["reason"] == "declined"


@pytest.mark.parametrize(("memory", "reason"), [
    ({"ok": True, "result": {"hits": []}}, None),
    ({"ok": False, "kind": "app_down"}, "memory_unavailable"),
    ({"ok": False, "kind": "timeout"}, "timeout"),
    ({"ok": False, "kind": "tool_error"}, "memory_error"),
])
def test_unavailable_memory_is_distinct_from_empty(family_app, monkeypatch, memory, reason):
    monkeypatch.setattr(fam_related._know, "recall", lambda *args, **kwargs: memory)
    payload = family_app.get(f"/api/records/{save_record()}/related").json()
    assert payload["reason"] == reason
    assert payload["ok"] is (reason is None)
    assert payload["items"] == []


def test_record_routes_keep_missing_and_unreadable_distinct(family_app):
    record = save_record()
    (service.data_dir() / "records" / f"{record}.json").write_text("broken", encoding="utf-8")
    assert family_app.get(f"/api/records/{record}").status_code == 500
    assert family_app.get(f"/api/records/{record}/related").json() == {"ok": False, "reason": "error"}
    assert family_app.get("/api/records/missing").status_code == 404
    for route in ("related.js", "uri-links.js"):
        script = family_app.get(f"/api/family/{route}")
        assert script.status_code == 200 and "javascript" in script.headers["content-type"]
