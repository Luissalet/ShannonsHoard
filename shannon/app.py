"""HTTP API and the workbench page."""
from __future__ import annotations

import os
import pathlib
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import service
from .hoard_link import fam_open, fam_related
from .hoard_link.copilot import install_copilot

STATIC = pathlib.Path(__file__).resolve().parent / "static"
app = FastAPI(title="Shannon's Hoard", version=service.VERSION)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
fam_open.install_fastapi(app)
# Serve the shared element. Only the record route below can query memory.
fam_related.install_fastapi(app, scope=lambda _: fam_related.DECLINE)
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


@app.post("/api/check")
def check(body: DesignIn):
    return _ok(service.check(body.design))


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
