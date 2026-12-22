import errno
import importlib
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from shannon import examples, service
from shannon.hoard_link import where


@pytest.fixture(autouse=True)
def isolated_records(monkeypatch, tmp_path):
    monkeypatch.setenv("SHANNON_DATA", str(tmp_path))


def test_copilot_info_uses_published_destination_without_discovery(monkeypatch):
    from shannon import app as module

    module = importlib.reload(module)
    probes = []
    destination = "http://127.0.0.1:6901"

    def discover(*args, **kwargs):
        probes.append("discovery")
        return [destination]

    async def capabilities(self, url, **kwargs):
        probes.append(url)
        return httpx.Response(200, json={"contract_version": 1})

    monkeypatch.setattr(where, "faustus_urls", discover)
    monkeypatch.setattr(httpx.AsyncClient, "get", capabilities)
    with TestClient(module.app) as client:
        cold = client.get("/api/copilot/info")
        assert cold.status_code == 200
        assert probes == []
        assert cold.json()["app_id"] == "shannon"
        assert cold.json()["settings_url"] is None

        refreshed = client.get("/api/copilot/info?recheck=1")
        assert refreshed.status_code == 200
        assert refreshed.json()["settings_url"] == destination + "/studio/settings"
        assert probes == ["discovery", destination + "/api/hoard-copilot/capabilities"]

        warm = client.get("/api/copilot/info")
        assert warm.json() == refreshed.json()
        assert len(probes) == 2

        launcher = client.get("/api/copilot/launcher.js")
        assert "/api/copilot/info?recheck=1" in launcher.text


def test_several_edits_of_a_design_at_once_all_stay():
    from concurrent.futures import ThreadPoolExecutor

    from shannon import library

    key = library.save(examples.get(), None, "Prueba")["id"]
    refs = [part["ref"] for part in library.design(key)["design"]["components"]]
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda ref: library.edit(key, components=[{"ref": ref, "label": f"pieza {ref}"}]), refs))
    saved = library.design(key)
    assert [part["label"] for part in saved["design"]["components"]] == [f"pieza {ref}" for ref in refs]
    assert saved["revision"] == str(len(refs) + 1)


@pytest.mark.parametrize("step", [6, 200])
def test_sensor_study_includes_both_range_endpoints(step):
    from shannon.app import app

    design = examples.get()
    design["sensor"].update(range=[0, 100], step=step, test_points=[{"value": 100}])
    response = TestClient(app, raise_server_exceptions=False).post(
        "/api/sensor", json={"design": design, "samples": 100}
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["rows"][0]["value"] == 0
    assert result["rows"][-1]["value"] == 100
    assert result["test_plan"]["points"][0]["expected_code"] == result["rows"][-1]["code"]


def test_sensor_study_serializes_saturation():
    from shannon.app import app

    design = examples.get()
    design["sensor"].update(range=[0, 100], step=6, adc_ref=2.0, test_points=[{"value": 100}])
    response = TestClient(app, raise_server_exceptions=False).post(
        "/api/sensor", json={"design": design, "samples": 100}
    )
    assert response.status_code == 200, response.text
    result = response.json()
    saturated = [row for row in result["rows"] if row["value"] in result["saturated_at"]]
    assert saturated
    assert all(row["resolution"] is None for row in saturated)
    unresolvable = [row for row in result["rows"] if row["resolution"] is None]
    assert unresolvable
    assert all(not row["meets_accuracy"] for row in unresolvable)
    assert any(row["resolution"] is not None for row in result["rows"])


def test_invalid_netlist_returns_structured_error_without_discarding_partial_imports():
    from shannon.app import app

    client = TestClient(app)
    invalid = client.post("/api/import/kicad", json={"netlist": "(not_an_export)"})
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["status"] == "invalid"

    fixture = Path(__file__).parent / "fixtures" / "machine-node.net"
    partial = client.post("/api/import/kicad", json={"netlist": fixture.read_text(encoding="utf-8")})
    assert partial.status_code == 200
    assert partial.json()["status"] == "needs-input"
    assert partial.json()["design"]["components"]


def test_failed_record_publish_cleans_temporary_file(monkeypatch, tmp_path):
    def fail_publish(src, dst):
        raise OSError(errno.ENOSPC, "disk full")

    with monkeypatch.context() as patch:
        patch.setattr(service.os, "replace", fail_publish)
        with pytest.raises(OSError, match="disk full"):
            service.check(examples.get())

    assert not list((tmp_path / "records").iterdir())
    saved = service.check(examples.get())
    assert service.record(saved["record_id"])["design"] == examples.get()



def oversized_netlist():
    fixture = Path(__file__).parent / "fixtures" / "machine-node.net"
    return fixture.read_text(encoding="utf-8").ljust(5_000_001)


def test_large_netlist_returns_http_413():
    from shannon.app import app

    response = TestClient(app).post("/api/import/kicad", json={"netlist": oversized_netlist()})
    assert response.status_code == 413
    detail = response.json()["detail"]
    assert detail["code"] == "netlist-too-large"
    assert len(response.content) < 500


@pytest.mark.parametrize("from_file", [False, True])
def test_mcp_rejects_large_netlist(tmp_path, from_file):
    from shannon.mcp_server import shannon_import_kicad

    text = oversized_netlist()
    if from_file:
        source = tmp_path / "synthetic.net"
        source.write_text(text, encoding="utf-8")
        result = shannon_import_kicad(netlist_path=str(source))
    else:
        result = shannon_import_kicad(netlist=text)
    assert result["status"] == "invalid"
    assert result["code"] == "netlist-too-large"
