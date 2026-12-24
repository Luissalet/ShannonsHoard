"""Things for the family, questions from other apps, changes an agent proposes and findings in Spanish."""
import copy
import struct

import pytest

from shannon import asks, design_proposals, examples, library, service
from shannon.phrases import es


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("SHANNON_DATA", str(tmp_path))
    return tmp_path


def saved(**changes):
    return library.save({**copy.deepcopy(examples.MACHINE_SENSOR), **changes})


def box_stl(path, outer, wall, floor):
    """An open box as STL: five solid slabs would overlap, so each wall is its own cuboid."""
    w, d, h = outer
    slabs = [((0, 0, 0), (w, d, floor)), ((0, 0, floor), (wall, d, h)), ((w - wall, 0, floor), (w, d, h)), ((wall, 0, floor), (w - wall, wall, h)), ((wall, d - wall, floor), (w - wall, d, h))]
    triangles = []
    for (x0, y0, z0), (x1, y1, z1) in slabs:
        v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        for a, b, c, e in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
            triangles += [(v[a], v[b], v[c]), (v[a], v[c], v[e])]
    path.write_bytes(b"\0" * 80 + struct.pack("<I", len(triangles)) + b"".join(struct.pack("<12fH", 0, 0, 0, *(n for p in t for n in p), 0) for t in triangles))


def test_a_case_says_whether_a_saved_board_goes_in(tmp_path):
    box_stl(tmp_path / "case.stl", (62, 35, 20), 2, 2)
    assert asks.case_fits(str(tmp_path / "case.stl"))["answer"]["verdict"] == "unknown"
    saved()
    good = asks.case_fits(str(tmp_path / "case.stl"))
    assert good["answer"]["verdict"] == "yes" and good["boards"][0]["margin_mm"] == pytest.approx(3, abs=.05), good
    box_stl(tmp_path / "small.stl", (57, 30, 20), 2, 2)
    assert asks.case_fits(str(tmp_path / "small.stl"))["answer"]["verdict"] == "no"
    box_stl(tmp_path / "solid.stl", (60, 40, 20), 2, 19.9)
    assert "maciza" in asks.case_fits(str(tmp_path / "solid.stl"))["answer"]["text"]["es"]


def test_a_sketch_is_compared_with_the_wiring_of_saved_designs():
    saved()
    assert asks.firmware_fits(examples.FIRMWARE)["answer"]["verdict"] == "yes"
    wrong = asks.firmware_fits(examples.FIRMWARE.replace("SENSOR_PIN 34", "SENSOR_PIN 35"))["answer"]
    assert wrong["verdict"] == "no" and "GPIO35" in wrong["text"]["es"]
    assert asks.firmware_fits("int main() { return 0; }")["answer"]["verdict"] == "unknown"


def test_a_part_is_found_by_how_a_person_names_it():
    saved()
    assert asks.part_uses("Resistencia 10k 1 %")["uses"][0]["refs"] == ["R1"]
    assert asks.part_uses("Placa ESP32 DevKit v1")["answer"]["verdict"] == "yes"
    assert asks.part_uses("Tornillos M3")["answer"]["verdict"] == "no"


def test_findings_are_written_in_spanish_too():
    broken = service.check(examples.get("wrong_pin"), save=False)
    assert "record_id" not in broken
    assert all(issue["message_es"] != issue["message"] for issue in broken["issues"])
    questions = service.check({**examples.MACHINE_SENSOR, "components": [{"ref": "R1", "kind": "resistor"}]}, save=False)
    assert questions["status"] == "needs-input" and all(text.startswith("¿") for text in questions["questions_es"])
    assert es("What is the value of R1?") == "¿Qué valor tiene R1?"
    assert es("something nobody wrote") == "something nobody wrote"


def test_an_agent_proposes_values_pins_and_parts_and_the_person_keeps_some():
    from fastapi.testclient import TestClient
    from shannon import agent_bridge
    from shannon.app import app
    client = TestClient(app)
    item = saved()
    store = agent_bridge.proposals
    store.close()
    store.data_dir = service.data_dir()
    headers = {"Authorization": f"Bearer {agent_bridge.token()}", "X-Hoard-Mode": "propose", "X-Agent-Session": "s1"}
    answer = client.post("/api/agent/call", headers=headers, json={"name": "shannon_edit_design", "reason": "Bajar la corriente del LED", "arguments": {
        "design_id": item["id"], "components": [{"ref": "R2", "value": 680, "tolerance": .01}, {"ref": "C2", "kind": "capacitor", "value": "10u"}],
        "nets": {"+3V3": ["U2.OUT", "U1.3V3", "R1.1", "C2.1"]}}}).json()
    assert answer["proposal"]["applied"] is False, answer
    assert library.design(item["id"])["revision"] == "1"
    whole = client.get(f"/api/family/proposals/{answer['proposal']['id']}").json()
    changes = {change["path"]: change for change in whole.get("proposal", whole)["changes"]}
    assert set(changes) == {"components/R2/value", "components/R2/tolerance", "components/C2", "nets/%2B3V3"} or len(changes) == 4, list(changes)
    keep = [change["id"] for path, change in changes.items() if path != "components/R2/tolerance"]
    done = client.post(f"/api/family/proposals/{answer['proposal']['id']}/decide", json={"keep": keep, "discard": [changes["components/R2/tolerance"]["id"]]}).json()
    assert done["ok"] and not done["failed"], done
    design = library.design(item["id"])["design"]
    parts = {part["ref"]: part for part in design["components"]}
    assert (parts["R2"]["value"], parts["R2"]["tolerance"], parts["C2"]["value"]) == (680, .05, "10u") and "C2.1" in design["nets"]["+3V3"]
    client.post(f"/api/family/proposals/{answer['proposal']['id']}/undo", json={"changes": [changes["components/R2/value"]["id"]]})
    assert {part["ref"]: part for part in library.design(item["id"])["design"]["components"]}["R2"]["value"] == 330
    store.close()


def test_things_have_a_drawing_a_list_and_a_report():
    from fastapi.testclient import TestClient
    from shannon.app import app
    client = TestClient(app)
    item = saved()
    record = service.check(examples.get("wrong_pin"))
    things = client.get("/api/family/things").json()["things"]
    assert {thing["kind"] for thing in things} == {"design", "record"}
    view = client.get("/api/family/things/preview", params={"uri": item["uri"]}).json()
    assert [block["as"] for block in view["blocks"]] == ["image", "table"]
    assert b"<svg" in client.get(view["blocks"][0]["src"]).content
    text = client.get("/api/family/material", params={"uri": record["record_uri"], "type": "text/markdown"}).json()["text"]
    assert "analogRead lee" in text or "el firmware" in text


def test_the_workbench_gets_the_notes_in_spanish_too():
    from shannon import examples, service
    design = examples.get(None)
    design = design.get("design", design)
    checked = service.check(design, save=False)
    assert checked["assumptions_es"][0].startswith("Modelo en continua")
    assert service.sensor(design, save=False)["test_plan"]["note_es"].startswith("Las bandas")
    assert service.enclosure(design)["note_es"].startswith("Caja abierta")
