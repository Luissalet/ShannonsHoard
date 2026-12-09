"""x-family.open: the Hub's own resolver turns a saved record's URI into the page that opens it."""
from __future__ import annotations

import importlib
import json
import os
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
HUB = Path(os.environ.get("HOARD_HUB_DIR") or ROOT.parent / "Hoard Hub")
RECORD = "20260102-030405-check-0a1b2c3d-00112233445566778899aabbccddeeff"

# (uri, path expected under the app's address)
CASES = [
    (f"hoard://shannon/record/{RECORD}", f"/?record={RECORD}"),
    ("hoard://shannon/record/a%20b", "/?record=a%20b"),
]
NOT_LINKED = ["hoard://shannon/example/first"]

RESOLVER = r'''
import json, sys
sys.path.insert(0, sys.argv[1])
from hoard_link.hub.open_uri import declared_patterns, resolve
data = json.loads(sys.stdin.read())
family = data["manifest"].get("x-family") or {}
patterns, errors = declared_patterns(family)
apps = [{"id": data["manifest"]["id"], "name": data["manifest"]["name"], "url": "http://app.test", "state": "running",
         "launchable": True, "family": family}]
print(json.dumps({"patterns": len(patterns), "errors": errors,
                  "results": [resolve(c[0], c[1], apps) for c in data["cases"]]}))
'''


def _manifest() -> dict:
    return json.loads((ROOT / "faustus-plugin.json").read_text(encoding="utf-8"))


def _hub_resolve(tmp_path: Path, cases: list) -> dict:
    python = next((HUB / rel for rel in (".venv/Scripts/python.exe", ".venv/bin/python", "venv/Scripts/python.exe",
                                         "venv/bin/python") if (HUB / rel).is_file()), None)
    if python is None or not (HUB / "hoard_link" / "hub" / "open_uri.py").is_file():
        pytest.skip("the Hub repository (with its venv) is not next to this one; set HOARD_HUB_DIR")
    script = tmp_path / "resolve_with_hub.py"
    script.write_text(RESOLVER, encoding="utf-8")
    out = subprocess.run([str(python), str(script), str(HUB)], input=json.dumps({"manifest": _manifest(), "cases": cases}),
                         capture_output=True, text=True, timeout=120, cwd=str(tmp_path))
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_open_patterns_are_valid_for_the_hub(tmp_path):
    declared = _manifest()["x-family"]["open"]
    assert declared == [{"uri": "hoard://shannon/record/{id}", "path": "/?record={id}"}]
    answer = _hub_resolve(tmp_path, [])
    assert answer["errors"] == [] and answer["patterns"] == len(declared) == 1


def test_a_record_uri_opens_its_page(tmp_path):
    answer = _hub_resolve(tmp_path, [[u, None] for u, _ in CASES] + [[u, None] for u in NOT_LINKED])
    results = answer["results"]
    for (uri, path), res in zip(CASES, results):
        assert res["ok"] and res["exact"], (uri, res)
        assert res["url"] == "http://app.test" + path, (uri, res["url"])
    for uri, res in zip(NOT_LINKED, results[len(CASES):]):
        assert res["exact"] is False and res["url"].rstrip("/") == "http://app.test", uri


def test_the_page_opens_the_record_named_in_its_address(tmp_path, monkeypatch):
    monkeypatch.setenv("SHANNON_DATA", str(tmp_path))
    from shannon import app as module
    module = importlib.reload(module)
    with TestClient(module.app) as client:
        first = client.get("/api/examples").json()[0]["id"]
        design = client.get(f"/api/examples/{first}").json()
        saved = client.post("/api/check", json={"design": design})
        assert saved.status_code == 200, saved.text
        record_id = saved.json()["record_id"]
        # The address the pattern builds is the home page with the record in its query: the page reads it and asks for the record.
        page = client.get("/", params={"record": record_id})
        assert page.status_code == 200
        assert "new URLSearchParams(location.search).get('record')" in page.text
        assert "openRecord(linkedRecord)" in page.text
        assert "api('/api/records/' + encodeURIComponent(id))" in page.text
        assert "const recordHref = (id) => '/?record=' + encodeURIComponent(id);" in page.text
        stored = client.get(f"/api/records/{record_id}")
        assert stored.status_code == 200 and stored.json()["id"] == record_id
        assert stored.json()["design"] == design
        assert [r["id"] for r in client.get("/api/records").json()] == [record_id]
        assert client.get("/api/records/nope-nope").status_code == 404
