"""Component list, design library, comparison and measurement files."""
import copy
import csv
import io

import pytest
from fastapi.testclient import TestClient

from shannon import bom, examples
from shannon.app import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("SHANNON_DATA", str(tmp_path))
    with TestClient(app) as started:
        yield started


def bench_sensor():
    """Two equal resistors in different positions and one with another tolerance."""
    design = examples.get()
    design["name"] = "Invented bench sensor"
    design["components"] += [{"ref": "R3", "kind": "resistor", "value": 10000, "tolerance": 0.01},
                             {"ref": "R4", "kind": "resistor", "value": "10k", "tolerance": 0.05}]
    design["nets"]["SENSE"].append("R3.1")
    design["nets"]["GND"].append("R3.2")
    return design


def test_equal_parts_keep_their_lines_and_share_one_group():
    listing = bom.component_list(bench_sensor())
    lines = {line["line_id"]: line for line in listing["lines"]}
    assert lines["R1"]["part_uri"] == lines["R3"]["part_uri"] == "hoard://shannon/component/resistor-10k-1pct"
    assert lines["R4"]["part_key"] == "resistor-10k-5pct"
    assert (lines["R1"]["value"], lines["R1"]["value_unit"], lines["R1"]["quantity"], lines["R1"]["unit"]) == (10000, "ohm", 1, "pcs")
    assert {"pin": "2", "net": "SENSE"} in lines["R1"]["connections"]
    group = next(group for group in listing["groups"] if "R1" in group["refs"])
    assert group["refs"] == ["R1", "R3"] and group["quantity"] == 2
    assert lines["PS1"]["fitted"] is False


def test_partial_netlist_is_listed_with_its_missing_values():
    listing = bom.component_list({"components": [{"ref": "R1", "kind": "resistor", "value": None}, {"ref": "R2", "kind": "resistor"},
                                                 {"ref": "J1", "kind": "connector", "pins": ["1"]}], "nets": {}})
    assert listing["incomplete"] == ["R1", "R2"]
    assert len(listing["groups"]) == 3, "two unknown resistors are not known to be equal"


def test_table_names_the_design_revision(client):
    saved = client.post("/api/designs", json={"design": bench_sensor()}).json()
    ref = {"uri": saved["uri"], "revision": saved["revision"]}
    rows = list(csv.DictReader(io.StringIO(bom.table_csv(bom.component_list(saved["design"]), ref).decode())))
    assert list(rows[0]) == [column["name"] for column in bom.table_columns()]
    assert {row["design_uri"] for row in rows} == {saved["uri"]} and {row["design_revision"] for row in rows} == {"1"}
    assert client.post("/api/components.csv", json={"design": saved["design"]}).content.startswith(b"\xef\xbb\xbfline_id,")


def test_library_keeps_revisions_and_drafts(client):
    draft = {"name": "Invented draft", "components": [{"ref": "R1", "kind": "resistor"}], "nets": {}}
    first = client.post("/api/designs", json={"design": draft}).json()
    assert first["revision"] == "1" and client.get("/api/records").json() == []
    again = client.post("/api/designs", json={"design": draft, "design_id": first["id"]}).json()
    assert again["revision"] == "1"
    draft["components"][0]["value"] = "4k7"
    second = client.post("/api/designs", json={"design": draft, "design_id": first["id"]}).json()
    assert second["revision"] == "2" and [row["revision"] for row in second["history"]] == ["2", "1"]
    old = client.get(f"/api/designs/{first['id']}", params={"revision": 1}).json()
    assert "value" not in old["design"]["components"][0] and old["latest"] == "2"
    assert [row["name"] for row in client.get("/api/designs", params={"q": "draft inv"}).json()] == ["Invented draft"]
    uses = client.get("/api/components/resistor-4.7k-5pct").json()["uses"]
    assert [(use["id"], use["refs"]) for use in uses] == [(first["id"], ["R1"])]
    assert client.delete(f"/api/designs/{first['id']}").json()["status"] == "deleted"
    assert client.get(f"/api/designs/{first['id']}").status_code == 404


def test_comparison_shows_value_wiring_and_verdict(client):
    base = examples.get()
    changed = copy.deepcopy(base)
    changed["components"][4]["value"] = "4k7"
    changed["nets"]["+3V3"].remove("R1.1")
    changed["nets"]["+5V"].append("R1.1")
    saved = client.post("/api/check", json={"design": base}).json()
    result = client.post("/api/compare", json={"before": saved["record_uri"], "after": changed}).json()
    assert result["changed"][0]["ref"] == "R1"
    assert {"field": "value", "before": 10000, "after": 4700} in result["changed"][0]["fields"]
    assert result["connections"] == [{"pin": "R1.1", "before": ["+3V3"], "after": ["+5V"]}]
    assert result["before"]["verdict"] == "clean" and result["after"]["verdict"] == "errors"
    assert any(issue["code"] == "pin-overvoltage" for issue in result["issues_new"])
    assert result["before"]["ref"]["uri"] == saved["record_uri"]
    assert len(client.get("/api/records").json()) == 1, "a comparison saves nothing"
    assert client.post("/api/compare", json={"before": base, "after": base}).json()["identical"] is True


@pytest.mark.parametrize("separator", [",", ";"])
def test_filled_template_matches_the_same_readings_typed_by_hand(client, separator):
    design = examples.get()
    text = client.post("/api/measurements/template.csv", json={"design": design}).content.decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text)))
    assert [row["value"] for row in rows] == ["0", "25", "100"]
    for row in rows:
        row["reading_1"], row["reading_2"] = row["expected_code"], str(int(row["expected_code"]) + 1)
    filled = io.StringIO()
    writer = csv.DictWriter(filled, rows[0], delimiter=separator)
    writer.writeheader()
    writer.writerows(rows)
    from_file = client.post("/api/measurements/csv", json={"design": design, "csv_text": filled.getvalue()}).json()
    readings = [{"value": float(row["value"]), "codes": [int(row["reading_1"]), int(row["reading_2"])]} for row in rows]
    by_hand = client.post("/api/measurements", json={"design": design, "readings": readings}).json()
    assert from_file["verdict"] == "pass" and from_file["results"] == by_hand["results"]
    assert client.post("/api/measurements/csv", json={"design": design, "csv_text": "a,b\n1,2"}).status_code == 422


def test_deleting_a_record_removes_it(client):
    record = client.post("/api/check", json={"design": examples.get()}).json()["record_id"]
    assert client.delete(f"/api/records/{record}").json()["status"] == "deleted"
    assert client.get(f"/api/records/{record}").status_code == 404
    assert client.delete(f"/api/records/{record}").status_code == 404
