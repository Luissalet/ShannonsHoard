"""HTTP API and the workbench page."""
from __future__ import annotations

import os
import pathlib
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import bom, compare, family_materials, handoffs, library, service
from .agent_bridge import proposals, router as agent_router
from .design import DesignError
from .hoard_link import fam_gestures, fam_open, fam_proposals, fam_related, family
from .hoard_link.copilot import install_copilot
from .phrases import es

STATIC = pathlib.Path(__file__).resolve().parent / "static"
app = FastAPI(title="Shannon's Hoard", version=service.VERSION)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.include_router(agent_router)
fam_open.install_fastapi(app)
# Serve the shared element. Only the record route below can query memory.
fam_related.install_fastapi(app, scope=lambda _: fam_related.DECLINE)
family_materials.install(app)
fam_proposals.install_fastapi(app, proposals)
handoffs.configure()  # the page reaches the Hub with this token from its first request
fam_gestures.install_fastapi(app, root=STATIC.parent)
install_copilot(app, "shannon", os.environ.get("SHANNON_DATA", str(STATIC.parents[1] / "data")), app_name="Shannon's Hoard")


class DesignIn(BaseModel):
    design: dict[str, Any]


class SensorIn(DesignIn):
    samples: int = Field(2000, ge=100, le=20000)
    seed: int = 7


class MeasureIn(DesignIn):
    readings: list[dict[str, Any]]
    noise_lsb: int = Field(4, ge=0, le=200)


class EnclosureIn(DesignIn):
    wall: float = Field(2.0, gt=0.4, le=20)
    clearance: float = Field(1.5, ge=0, le=20)
    cable_hole: float = Field(6.0, gt=0, le=40)


class KicadIn(BaseModel):
    netlist: str = Field(json_schema_extra={"maxLength": service.MAX_NETLIST_CHARS})
    name: str = "KiCad netlist"
    supplies: list[dict[str, Any]] | None = None


def _csv(text: str | bytes, filename: str) -> Response:
    data = text if isinstance(text, bytes) else text.encode("utf-8")
    return Response(b"\xef\xbb\xbf" + data, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _found(fn):
    """Run ``fn``; a missing saved item is a 404 and a design that cannot be read a 422 with its questions."""
    try:
        return fn()
    except KeyError:
        raise HTTPException(404, "not found") from None
    except DesignError as error:
        raise HTTPException(422, {"status": "needs-input" if error.questions else "invalid", "error": str(error),
                                  "questions": error.questions, "error_es": es(str(error)),
                                  "questions_es": [es(question) for question in error.questions]}) from None


def _ok(res):
    if isinstance(res, dict) and res.get("status") in ("invalid", "needs-input"):
        raise HTTPException(422, res)
    return res


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    return {"service": "shannon-hoard", "version": service.VERSION}


@app.get("/api/parts")
def parts():
    return service.parts()


@app.get("/api/examples")
def examples():
    return service.example_list()


@app.get("/api/examples/{example_id}")
def example(example_id: str):
    try:
        return service.example(example_id)
    except KeyError:
        raise HTTPException(404, "unknown example")


class CheckIn(DesignIn):
    save: bool = True


@app.post("/api/check")
def check(body: CheckIn):
    """``save: false`` answers without leaving a record: the page checks while the design is being edited."""
    return _ok(service.check(body.design, body.save))


@app.post("/api/sensor")
def sensor(body: SensorIn):
    return _ok(service.sensor(body.design, body.samples, body.seed))


@app.post("/api/firmware/header")
def header(body: DesignIn):
    res = _ok(service.firmware_header(body.design))
    return PlainTextResponse(res["header"], headers={"Content-Disposition": 'attachment; filename="sensor_table.h"'})


@app.post("/api/measurements")
def measurements(body: MeasureIn):
    return _ok(service.measurements(body.design, body.readings, body.noise_lsb))


class MeasureCsvIn(DesignIn):
    csv_text: str
    noise_lsb: int = Field(4, ge=0, le=200)


@app.post("/api/measurements/template.csv")
def measurement_template(body: DesignIn):
    return _csv(_ok(service.measurement_template(body.design))["csv"], "measurements.csv")


@app.post("/api/measurements/csv")
def measurements_csv(body: MeasureCsvIn):
    return _ok(service.measurements_csv(body.design, body.csv_text, body.noise_lsb))


@app.post("/api/enclosure")
def enclosure(body: EnclosureIn):
    return _ok(service.enclosure(body.design, body.wall, body.clearance, body.cable_hole))


@app.post("/api/import/kicad")
def import_kicad(body: KicadIn):
    result = service.import_kicad(body.netlist, body.name, body.supplies)
    if result["status"] == "invalid":
        status = 413 if result.get("code") == "netlist-too-large" else 422
        raise HTTPException(status, result)
    return result


@app.get("/api/records")
def records(limit: int = 100):
    return service.records(limit)


@app.get("/api/records/{record_id}")
def record(record_id: str):
    try:
        return service.record(record_id)
    except KeyError:
        raise HTTPException(404, "unknown record")
    except (OSError, ValueError):
        raise HTTPException(500, "record could not be read")


@app.delete("/api/records/{record_id}")
def delete_record(record_id: str):
    return _found(lambda: service.delete_record(record_id))


@app.get("/api/records/{record_id}/enclosures")
def record_enclosures(record_id: str):
    return library.enclosures(record_id)


@app.post("/api/records/{record_id}/enclosures/{number}/refresh")
def refresh_enclosure(record_id: str, number: int):
    return _found(lambda: handoffs.refresh_enclosure(record_id, number))


# ---------- design library ----------
class SaveIn(DesignIn):
    design_id: str | None = None
    name: str | None = None


@app.get("/api/designs")
def designs(q: str = "", limit: int = 100):
    return library.designs(q, limit)


@app.post("/api/designs")
def save_design(body: SaveIn):
    return _found(lambda: library.save(body.design, body.design_id, body.name))


@app.get("/api/designs/{design_id}")
def saved_design(design_id: str, revision: str | None = None):
    return _found(lambda: library.design(design_id, revision))


@app.delete("/api/designs/{design_id}")
def delete_design(design_id: str):
    return _found(lambda: library.delete(design_id))


# ---------- components ----------
@app.post("/api/components")
def components(body: DesignIn):
    return _found(lambda: bom.component_list(body.design))


@app.post("/api/components.csv")
def components_csv(body: DesignIn):
    return _csv(_found(lambda: bom.table_csv(bom.component_list(body.design))), "components.csv")


@app.get("/api/components/{part_key}")
def component_uses(part_key: str):
    return {"part_key": part_key, "uri": bom.part_uri(part_key), "uses": library.component_uses(part_key)}


class CompareIn(BaseModel):
    before: dict[str, Any] | str
    after: dict[str, Any] | str


@app.post("/api/compare")
def compare_designs(body: CompareIn):
    return _found(lambda: compare.compare_references(body.before, body.after))


# ---------- family ----------
@app.post("/api/family/attach_enclosure")
def attach_enclosure(delivery: handoffs.EnclosureDelivery):
    return handoffs.attach_enclosure(delivery)


@app.get("/api/family/deliveries/{request_id}")
def family_delivery(request_id: str):
    return handoffs.receipt(request_id)


@app.get("/api/projects")
def projects(q: str = ""):
    return handoffs.project_choices(q)


@app.post("/api/family/start/{app_id}")
def start_app(app_id: str):
    """Start one of the apps this page sends to, through the Hub."""
    if app_id not in ("atlas", "dantzig", "vulcan", "maxwell"):
        raise HTTPException(404, "not a destination")
    handoffs.configure()
    answer = family.call("hub", "hub_start_app", {"app": app_id, "wait": True}, timeout=60)
    return {"ok": bool(answer.get("ok")) and (answer.get("result") or {}).get("ok", True) is not False}


@app.get("/api/{kind}s/{key}/deliveries")
def sent(kind: str, key: str):
    return library.deliveries(_found(lambda: handoffs.source(kind, key))["ref"]["uri"])


@app.post("/api/{kind}s/{key}/send/parts")
def send_parts(kind: str, key: str, body: handoffs.LotRequest):
    return _found(lambda: handoffs.send_parts(kind, key, body))


@app.post("/api/{kind}s/{key}/send/table")
def send_table(kind: str, key: str, body: handoffs.Destination):
    return _found(lambda: handoffs.send_table(kind, key, body))


@app.post("/api/{kind}s/{key}/build-enclosure")
def build_enclosure(kind: str, key: str, body: handoffs.EnclosureBuild):
    return _found(lambda: handoffs.build_enclosure(kind, key, body))


@app.post("/api/{kind}s/{key}/publish")
def publish(kind: str, key: str):
    return _found(lambda: handoffs.publish(kind, key))


@app.get("/api/records/{record_id}/related")
def related_record(record_id: str):
    headers = {"Cache-Control": "no-store"}
    try:
        rec = service.record(record_id)
    except KeyError:
        return JSONResponse(fam_related.declined(), headers=headers)
    except (OSError, ValueError):
        return JSONResponse({"ok": False, "reason": "error"}, headers=headers)

    name = rec.get("name")
    if rec["private"]:
        return JSONResponse(fam_related.declined("private"), headers=headers)
    if not isinstance(name, str) or len(fam_related.query_for(name)["terms"]) < 2:
        return JSONResponse({"ok": True, "items": [], "apps": []}, headers=headers)

    result = fam_related.related(
        uri=rec["uri"], title=name, scope=fam_related.DEFAULT_SCOPE, exclude_app="shannon", limit=6, timeout_s=4.0,
    )
    if result["ok"]:
        items = []
        for item in result["items"]:
            target = fam_open.parse(item["uri"])
            if not target or not target["id"]:
                continue
            locator = item.get("locator") or target["locator"]
            uri = target["uri"] + ("#" + quote(locator, safe="") if locator else "")
            items.append(item | {"uri": uri})
        # The rendered entries are opened via the shared URI resolver, never via an app's reported URL.
        result = result | {"items": items, "apps": [{"app": row["app"], "name": row["name"]} for row in result["apps"]]}
    return JSONResponse(result, headers=headers)
