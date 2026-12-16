"""Family deliveries: what Shannon attaches when asked, and what it sends."""
import base64
import csv
import io

import pytest
from fastapi.testclient import TestClient

from shannon import examples, handoffs, library, service
from shannon.app import app
from shannon.hoard_link.tokens import read_or_create_token

PROJECT = {"uri": "hoard://atlas/project/invented", "revision": "1"}
MODEL = {"uri": "hoard://vulcan/model/7", "revision": "2"}
STUDY = {"uri": "hoard://maxwell/record/study-7", "revision": "study-7"}


class Family:
    """The other apps, as the Hub reaches them."""

    def __init__(self):
        self.calls, self.lots, self.stopped, self.lose, self.members = [], {}, set(), 0, ["shannon"]

    def __call__(self, app_id, tool, args=None, *, timeout_s=120.0):
        self.calls.append((app_id, tool, args))
        if app_id in self.stopped:
            return {"ok": False, "kind": "app_down", "error": f"{app_id} unreachable", "data": None}
        return {"ok": True, "kind": "", "error": "", "data": getattr(self, tool)(args)} if not self._lost(tool, args) else {
            "ok": False, "kind": "timeout", "error": "timeout", "data": None}

    def _lost(self, tool, args):
        if tool != "plan_from_parts" or not self.lose:
            return False
        self.lose -= 1
        self.plan_from_parts(args)
        return True

    def plan_from_parts(self, args):
        return self.lots.setdefault(args["request_id"], {
            "status": "done", "request_id": args["request_id"], "outputs": [], "details": {},
            "result": {"uri": f"hoard://dantzig/plan/{len(self.lots) + 1}", "revision": "1"}})

    def family_delivery_get(self, args):
        return self.lots.get(args["request_id"], {"status": "missing", **args})

    def atlas_project_create(self, args):
        return {"ok": True, "project": {"id": "made", "name": args["name"], "created": 5, "sphere": "personal"}}

    def atlas_project(self, args):
        return {"ok": True, "project": {"id": args["project_id"], "members": self.members}}

    def atlas_project_update(self, args):
        self.members = args["members"]
        return {"ok": True}

    def atlas_file_upload(self, args):
        self.table = base64.b64decode(args["data"])
        assert args["size"] == len(self.table)
        return {"file": {"uri": "hoard://atlas/file/table", "revision": "sha256:invented"}}

    def register_design_table(self, args):
        return {"status": "done", "request_id": args["request_id"], "result": args["payload"]["table"]["file"], "outputs": [], "details": {}}

    def cad_from_text(self, args):
        return {"ok": True, "id": 11 if "lid" not in args["spec"]["name"] else 12}

    def model_info(self, args):
        return {"id": args["id"], "name": "Invented case", "bbox": [62.0, 35.0, 17.5] if args["id"] != 8 else [40, 20, 10]}

    def maxwell_records(self, args):
        return {"id": args["record_id"], "name": "Invented study", "output": {"physics": "thermal", "summary": {"max_temperature": 41.5}},
                "input": {"problem": {"domain": {"source_ref": MODEL}}}}


@pytest.fixture
def family(monkeypatch):
    fake = Family()
    monkeypatch.setattr(handoffs, "call_tool", fake)
    return fake


@pytest.fixture
def client(monkeypatch, tmp_path, family):
    monkeypatch.setenv("SHANNON_DATA", str(tmp_path))
    with TestClient(app) as started:
        started.headers["Authorization"] = "Bearer " + read_or_create_token(tmp_path / "mcp-token")
        yield started


def delivery(design, request_id="case-1", **payload):
    return {"v": 1, "request_id": request_id, "flow_id": "invented", "origin": STUDY, "scope": {"sphere": "personal"},
            "project": PROJECT, "payload": {"design": design, "model": MODEL, "study": STUDY, "unit": "mm", **payload}}


def save(client, name="Invented bench sensor"):
    design = examples.get()
    design["name"] = name
    return client.post("/api/designs", json={"design": design}).json()


def call(client, tool, arguments):
    answer = client.post("/api/agent/call", json={"name": tool, "arguments": arguments, "caller": "test"})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_enclosure_is_attached_once_with_its_fit_and_study(client):
    record = client.post("/api/check", json={"design": examples.get()}).json()["record_id"]
    ref = handoffs.source("record", record)["ref"]
    message = delivery(ref)
    answer = call(client, "attach_enclosure", message)
    assert answer["status"] == "done"
    assert answer["result"] == {"uri": service.record_uri(record), "revision": ref["revision"], "locator": "enclosure:1"}
    assert answer["details"]["model_facts"]["fits"] is True
    assert answer["details"]["study_facts"]["quantities"] == [{"quantity": "max_temperature", "value": 41.5, "unit": "°C"}]
    assert answer["details"]["study_facts"]["same_geometry"] is True
    assert call(client, "attach_enclosure", message) == answer
    assert call(client, "family_delivery_get", {"request_id": "case-1"}) == answer
    changed = delivery(ref, model={**MODEL, "revision": "3"})
    assert call(client, "attach_enclosure", changed)["code"] == "request_mismatch"
    assert len(client.get(f"/api/records/{record}/enclosures").json()) == 1
    stale = call(client, "attach_enclosure", delivery({**ref, "revision": "other"}, "case-2"))
    assert stale["code"] == "revision_unavailable"


def test_enclosure_for_a_saved_design_records_its_exact_revision(client, family):
    saved = save(client)
    saved["design"]["components"][4]["value"] = "12k"
    client.post("/api/designs", json={"design": saved["design"], "design_id": saved["id"]})
    family.stopped = {"maxwell", "vulcan"}
    answer = call(client, "attach_enclosure", delivery({"uri": saved["uri"], "revision": "1"}, model={**MODEL, "uri": "hoard://vulcan/model/8"}))
    record = answer["result"]["uri"].rsplit("/", 1)[1]
    assert service.record(record)["kind"] == "enclosure"
    assert service.record(record)["design"]["components"][4]["value"] == "10k"
    assert "model_facts" not in answer["details"]
    family.stopped = set()
    later = client.post(f"/api/records/{record}/enclosures/1/refresh").json()
    assert later["updated"] and later["model_facts"]["fits"] is False
    assert later["study_facts"]["same_geometry"] is False, "the study used another model"


def test_parts_go_to_the_workshop_line_by_line(client, family):
    saved = save(client)
    body = {"quantity": 3, "requested_by": "2027-02-01", "project": PROJECT, "scope": {"sphere": "personal"}}
    family.lose = 1
    lost = client.post(f"/api/designs/{saved['id']}/send/parts", json=body).json()
    assert lost["status"] == "failed" and lost["retryable"]
    answer = client.post(f"/api/designs/{saved['id']}/send/parts", json=body).json()
    assert answer["status"] == "done" and len(family.lots) == 1, "the lost answer is recovered, not repeated"
    sent = next(args for app_id, tool, args in family.calls if tool == "plan_from_parts")
    parts = {part["line_id"]: part for part in sent["payload"]["parts"]}
    assert "PS1" not in parts and len(parts) == 9
    assert family.members == ["shannon", "dantzig"], "the workshop can save its plan in the project"
    assert parts["R1"]["part_ref"] == {"uri": "hoard://shannon/component/resistor-10k-1pct", "revision": "1",
                                       "locator": f"design:{saved['id']}:R1"}
    assert sent["origin"] == {"uri": saved["uri"], "revision": "1"} and sent["payload"]["quantity"] == 3
    [receipt] = client.get(f"/api/designs/{saved['id']}/deliveries").json()
    assert receipt["response"]["result"]["uri"] == "hoard://dantzig/plan/1"
    family.stopped = {"dantzig"}
    stopped = client.post(f"/api/designs/{saved['id']}/send/parts", json={**body, "quantity": 4}).json()
    assert (stopped["code"], stopped["app"]) == ("app_down", "dantzig")


def test_table_is_registered_with_the_design_revision(client, family):
    saved = save(client)
    answer = client.post(f"/api/designs/{saved['id']}/send/table", json={}).json()
    assert answer["status"] == "done"
    app_id, tool, args = family.calls[-1]
    assert (app_id, tool) == ("atlas", "register_design_table")
    assert args["project"]["uri"] == "hoard://atlas/project/made" and args["payload"]["design"] == {"uri": saved["uri"], "revision": "1"}
    rows = list(csv.DictReader(io.StringIO(family.table.decode())))
    assert len(rows) == 10 and {row["design_revision"] for row in rows} == {"1"}
    assert [column["name"] for column in args["payload"]["columns"]] == list(rows[0])


def test_case_and_lid_are_made_and_attached(client, family):
    saved = save(client)
    family.stopped = {"vulcan"}
    assert client.post(f"/api/designs/{saved['id']}/build-enclosure", json={}).json()["app"] == "vulcan"
    family.stopped = set()
    answer = client.post(f"/api/designs/{saved['id']}/build-enclosure", json={}).json()
    assert [ref["uri"] for ref in answer["outputs"]] == ["hoard://vulcan/model/11", "hoard://vulcan/model/12"]
    record = answer["result"]["uri"].rsplit("/", 1)[1]
    assert library.enclosures(record)[0]["model"]["uri"] == "hoard://vulcan/model/11"
    assert client.post(f"/api/designs/{saved['id']}/build-enclosure", json={}).json() == answer
    assert sum(tool == "cad_from_text" for _, tool, _ in family.calls) == 3


def test_private_designs_are_not_published(client, monkeypatch):
    published = []
    monkeypatch.setattr(handoffs.fam_know, "remember", lambda item, **options: published.append(item) or {"ok": True})
    saved = save(client)
    assert client.post(f"/api/designs/{saved['id']}/publish").json() == {"ok": True, "uri": saved["uri"]}
    assert published[0]["title"] == "Invented bench sensor" and "R1: 10kΩ ±1 %" in published[0]["text"]
    private = client.post("/api/designs", json={"design": {**examples.get(), "private": True}}).json()
    assert client.post(f"/api/designs/{private['id']}/publish").json()["kind"] == "private"
    assert len(published) == 1


def test_shared_route_lists_the_tools_and_answers_health(client):
    tools = {tool["name"]: tool for tool in client.get("/api/agent/tools").json()["tools"]}
    assert {"attach_enclosure", "family_delivery_get", "shannon_components"} <= set(tools)
    assert tools["shannon_health"]["annotations"]["readOnlyHint"] is True
    assert call(client, "shannon_health", {})["ok"] is True
