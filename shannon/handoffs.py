"""Family deliveries: the enclosure another app attaches to a design, and the
parts list and tables Shannon sends. Every delivery keeps its receipt."""
from __future__ import annotations

import base64
import hashlib
import json
from datetime import date
from typing import Any, Literal
from urllib.parse import quote

from pydantic import BaseModel, Field

from . import bom, library, service
from .design import DesignError
from .hoard_link import fam_know, fam_open, family
from .hoard_link._famsvc import call_tool

MILLIMETRES = {"mm": 1.0, "cm": 10.0, "m": 1000.0}


class Ref(BaseModel):
    uri: str
    revision: str
    locator: str | None = None


class EnclosurePayload(BaseModel):
    design: Ref
    model: Ref
    study: Ref | None = None
    unit: Literal["mm", "cm", "m"]


class EnclosureDelivery(BaseModel):
    v: int
    request_id: str = Field(min_length=1)
    flow_id: str
    origin: Ref
    scope: dict[str, Any]
    project: Ref
    payload: EnclosurePayload


class Destination(BaseModel):
    """Where a design goes. Without a project, one named after the design is created."""
    project: Ref | None = None
    scope: dict[str, Any] | None = None
    revision: str | None = None


class LotRequest(Destination):
    quantity: int = Field(1, ge=1)
    requested_by: date
    refs: list[str] | None = None
    include_supplies: bool = False


class EnclosureBuild(Destination):
    wall: float = Field(2.0, gt=0.4, le=20)
    clearance: float = Field(1.5, ge=0, le=20)
    cable_hole: float = Field(6.0, gt=0, le=40)


def configure() -> None:
    family.configure("shannon", str(service.data_dir()))


def plain(ref: Ref | None) -> dict | None:
    return ref.model_dump(exclude_none=True) if ref else None


def failed(request_id: str, code: str, retryable: bool = False, **extra) -> dict:
    return {"status": "failed", "request_id": request_id, "code": code, "retryable": retryable, **extra}


# ---------- what a delivery is about ----------
def record_revision(record: dict) -> str:
    return library.digest(record.get("design"))[:16]


def source(kind: str, key: str, revision: str | None = None) -> dict:
    """A saved design or record as ``{kind, id, name, design, private, ref}``."""
    if kind == "design":
        saved = library.design(key, revision)
        return {"kind": kind, "id": key, "name": saved["name"], "design": saved["design"], "private": saved["private"],
                "ref": {"uri": saved["uri"], "revision": saved["revision"]}}
    if kind == "record":
        saved = service.record(key)
        return {"kind": kind, "id": key, "name": str(saved.get("name") or "unnamed design"), "design": saved["design"],
                "private": saved["private"], "ref": {"uri": saved["uri"], "revision": record_revision(saved)}}
    raise KeyError(kind)


def referenced(ref: Ref) -> dict | None:
    """The saved design or record a family reference names, at that exact revision."""
    address = fam_open.parse(ref.uri)
    if not address or address["app"] != "shannon" or address["kind"] not in ("record", "design"):
        return None
    try:
        found = source(address["kind"], address["id"], ref.revision if address["kind"] == "design" else None)
    except (KeyError, OSError, ValueError):
        return None
    if address["kind"] == "record" and ref.revision not in (found["ref"]["revision"], address["id"]):
        return None
    return found


# ---------- attach_enclosure ----------
def _study_facts(study: dict, model: dict) -> dict | None:
    address = fam_open.parse(study["uri"])
    if not address or address["app"] != "maxwell":
        return None
    answer = call_tool("maxwell", "maxwell_records", {"record_id": address["id"]}, timeout_s=5)
    record = answer.get("data") if answer.get("ok") else None
    if not isinstance(record, dict) or not isinstance(record.get("output"), dict):
        return None
    summary = record["output"].get("summary") or {}
    units = {"min_temperature": "°C", "max_temperature": "°C", "max_displacement": "m", "max_von_mises": "Pa", "mass": "kg"}
    geometry = (((record.get("input") or {}).get("problem") or {}).get("domain") or {}).get("source_ref")
    facts = {"name": record.get("name"), "physics": record["output"].get("physics"), "geometry": geometry,
             "quantities": [{"quantity": key, "value": summary[key], "unit": unit} for key, unit in units.items()
                            if isinstance(summary.get(key), (int, float))]}
    if geometry:
        same = fam_open.parse(geometry.get("uri") or "")
        current = fam_open.parse(model["uri"])
        facts["same_geometry"] = bool(same and current and same["uri"] == current["uri"]
                                      and geometry.get("revision") == model.get("revision"))
    return facts


def _model_facts(model: dict, unit: str, board: dict | None) -> dict | None:
    address = fam_open.parse(model["uri"])
    if not address or address["app"] != "vulcan" or not address["id"].isdigit():
        return None
    answer = call_tool("vulcan", "model_info", {"id": int(address["id"])}, timeout_s=5)
    info = answer.get("data") if answer.get("ok") else None
    info = info.get("model", info) if isinstance(info, dict) else None
    size = info.get("bbox") if isinstance(info, dict) else None
    if not isinstance(size, list) or len(size) != 3:
        return None
    outer = [round(float(side) * MILLIMETRES[unit], 3) for side in size]
    facts = {"name": info.get("name"), "outer_mm": outer}
    try:
        needed = [float(board[key]) for key in ("width_mm", "depth_mm", "height_mm")]
    except (KeyError, TypeError, ValueError):
        return facts
    margins = [round(have - need, 3) for have, need in zip(sorted(outer), sorted(needed))]
    return facts | {"board_mm": needed, "margin_mm": min(margins), "fits": min(margins) > 0}


def enclosure_facts(design: dict, model: dict, study: dict | None, unit: str) -> dict:
    """What the owners of the model and the study say about them. Absent when they do not answer."""
    configure()
    facts = {"model_facts": _model_facts(model, unit, design.get("board")),
             "study_facts": _study_facts(study, model) if study else None}
    return {key: value for key, value in facts.items() if value}


def receipt(request_id: str) -> dict:
    found = library.rows("SELECT response FROM inbox WHERE request_id=?", (request_id,))
    return json.loads(found[0]["response"]) if found else {"status": "missing", "request_id": request_id}


def _known(db, request_id: str, fingerprint: str) -> dict | None:
    row = db.execute("SELECT fingerprint, response FROM inbox WHERE request_id=?", (request_id,)).fetchone()
    if row is None:
        return None
    return json.loads(row["response"]) if row["fingerprint"] == fingerprint else failed(request_id, "request_mismatch")


def attach_enclosure(delivery: EnclosureDelivery) -> dict:
    """Attach a case model and its thermal study to the design record they were made for."""
    request_id, payload = delivery.request_id, delivery.payload
    if delivery.v != 1:
        return failed(request_id, "unsupported_version")
    fingerprint = library.digest(delivery.model_dump(mode="json"))
    if library.path().is_file():
        with library.writer() as db:
            if known := _known(db, request_id, fingerprint):
                return known
    target = referenced(payload.design)
    if target is None:
        return failed(request_id, "revision_unavailable")
    model, study = plain(payload.model), plain(payload.study)
    body = {"model": model, "study": study, "unit": payload.unit, "design": target["ref"], "origin": plain(delivery.origin),
            "project": plain(delivery.project), "flow_id": delivery.flow_id,
            **enclosure_facts(target["design"], model, study, payload.unit)}
    created = None
    try:
        with library.writer() as db:
            if known := _known(db, request_id, fingerprint):
                return known
            if target["kind"] == "record":
                record_id, revision = target["id"], target["ref"]["revision"]
            else:                                   # the record keeps the exact revision of the saved design
                record_id = created = service.save_record("enclosure", target["design"], {"status": "attached", "design_ref": target["ref"]})
                revision = record_revision({"design": target["design"]})
            number = db.execute("INSERT INTO enclosures(record_id, created, body) VALUES (?,?,?)",
                                (record_id, library.now(), library.encoded(body))).lastrowid
            answer = {"status": "done", "request_id": request_id,
                      "result": {"uri": service.record_uri(record_id), "revision": revision, "locator": f"enclosure:{number}"},
                      "outputs": [], "details": {key: body[key] for key in ("design", "model", "study", "unit", "model_facts", "study_facts")
                                                 if body.get(key)}}
            db.execute("INSERT INTO inbox VALUES (?,?,?)", (request_id, fingerprint, library.encoded(answer)))
    except BaseException:
        if created:
            service.delete_record(created)
        raise
    return answer


def refresh_enclosure(record_id: str, number: int) -> dict:
    """Ask the owners of the model and the study again, for an attachment made while they were stopped."""
    record = service.record(record_id)
    attached = next((item for item in library.enclosures(record_id) if item["id"] == number), None)
    if attached is None:
        raise KeyError(number)
    facts = enclosure_facts(record["design"], attached["model"], attached.get("study"), attached["unit"])
    body = {key: value for key, value in attached.items() if key not in ("id", "attached")} | facts
    with library.writer() as db:
        db.execute("UPDATE enclosures SET body=? WHERE id=?", (library.encoded(body), number))
    return {**attached, **facts, "updated": bool(facts)}


# ---------- projects ----------
def _project(row: dict) -> dict:
    return {"name": row["name"], "project": {"uri": "hoard://atlas/project/" + quote(row["id"], safe=""),
                                             "revision": str(row.get("revision") or row["created"])},
            "scope": {"sphere": row.get("sphere") or "personal", "project": row["id"]}}


def project_choices(query: str = "") -> dict:
    configure()
    answer = call_tool("atlas", "atlas_projects", {"query": query, "state": "active"}, timeout_s=6)
    if not answer["ok"]:
        return {"ok": False, "kind": answer["kind"], "projects": []}
    return {"ok": True, "projects": [_project(row) for row in (answer["data"] or {}).get("projects") or []
                                     if row.get("id") and row.get("created") is not None]}


def _include(project: dict, app: str) -> None:
    """Make the receiving app a member of the project, so that it can save its results there."""
    address = fam_open.parse(project["uri"])
    if not address or address["app"] != "atlas":
        return
    answer = call_tool("atlas", "atlas_project", {"project_id": address["id"]}, timeout_s=6)
    members = ((answer.get("data") or {}).get("project") or {}).get("members") if answer["ok"] else None
    if isinstance(members, list) and app not in members:
        call_tool("atlas", "atlas_project_update", {"project_id": address["id"], "members": [*members, app]}, timeout_s=6)


def _destination(item: dict, wanted: Destination, receiver: str | None = None) -> dict:
    if wanted.project:
        if receiver:
            _include(plain(wanted.project), receiver)
        return {"project": plain(wanted.project), "scope": wanted.scope or {"sphere": "personal"}}
    made = call_tool("atlas", "atlas_project_create", {
        "name": item["name"], "owner": "shannon", "request_id": f"shannon:{item['kind']}:{item['id']}"}, timeout_s=8)
    row = (made.get("data") or {}).get("project") if made["ok"] else None
    if not row:
        return {"code": made.get("kind") or "project_unavailable"}
    place = {key: value for key, value in _project(row).items() if key != "name"}
    if receiver:
        _include(place["project"], receiver)
    return place


# ---------- sending ----------
def _send(item: dict, action: str, app: str, tool: str, payload: dict, place: dict) -> dict:
    identity = {"action": action, "origin": item["ref"], "project": place["project"]["uri"], "payload": payload}
    request_id = "shannon:" + library.digest(identity)
    arguments = {"v": 1, "request_id": request_id, "flow_id": f"shannon:{item['id']}", "origin": item["ref"],
                 "scope": place["scope"], "project": place["project"], "payload": payload}
    with library.writer() as db:
        repeated = not db.execute("INSERT OR IGNORE INTO sent VALUES (?,?,?,?,?,NULL)", (
            request_id, item["ref"]["uri"], action, library.now(), library.encoded(arguments))).rowcount
        row = db.execute("SELECT arguments, response FROM sent WHERE request_id=?", (request_id,)).fetchone()
    if row["response"] and json.loads(row["response"]).get("status") == "done":
        return json.loads(row["response"])
    arguments = json.loads(row["arguments"])        # a retry repeats the first call, word for word
    answer = None
    if repeated:
        earlier = call_tool(app, "family_delivery_get", {"request_id": request_id}, timeout_s=8)
        if earlier["ok"] and (earlier["data"] or {}).get("status") in ("done", "pending"):
            answer = earlier["data"]
    if answer is None:
        reply = call_tool(app, tool, arguments, timeout_s=20)
        answer = reply["data"] if reply["ok"] and isinstance(reply["data"], dict) else failed(
            request_id, reply.get("kind") or "unconfirmed_destination", True, app=app, error=reply.get("error") or "")
    if answer.get("status") == "done" and not (answer.get("result") or {}).get("uri"):
        answer = failed(request_id, "unconfirmed_destination", True, app=app)
    with library.writer() as db:
        db.execute("UPDATE sent SET response=? WHERE request_id=?", (library.encoded(answer), request_id))
    return answer


def lot_parts(item: dict, refs: list[str] | None = None, include_supplies: bool = False) -> list[dict]:
    """One part per reference. Its address names the part; the locator, where the schematic uses it."""
    lines = bom.component_list(item["design"])["lines"]
    unknown = set(refs or ()) - {line["line_id"] for line in lines}
    if unknown:
        raise DesignError("the design has no component " + ", ".join(sorted(unknown)))
    chosen = [line for line in lines if (line["line_id"] in refs if refs else line["fitted"] or include_supplies)]
    return [{"line_id": line["line_id"], "label": line["description"], "quantity": line["quantity"], "unit": line["unit"],
             "part_ref": {"uri": line["part_uri"], "revision": item["ref"]["revision"],
                          "locator": f"{item['kind']}:{item['id']}:{line['line_id']}"}} for line in chosen]


def send_parts(kind: str, key: str, request: LotRequest) -> dict:
    item = source(kind, key, request.revision)
    parts = lot_parts(item, request.refs, request.include_supplies)
    if not parts:
        raise DesignError("the design has no parts to prepare")
    configure()
    place = _destination(item, request, "dantzig")
    if "code" in place:
        return failed("", place["code"], True, app="atlas")
    return _send(item, "plan_from_parts", "dantzig", "plan_from_parts", {
        "name": item["name"], "parts": parts, "quantity": request.quantity, "requested_by": request.requested_by.isoformat()}, place)


def send_table(kind: str, key: str, request: Destination) -> dict:
    item = source(kind, key, request.revision)
    content = bom.table_csv(bom.component_list(item["design"]), item["ref"])
    configure()
    place = _destination(item, request)
    if "code" in place:
        return failed("", place["code"], True, app="atlas")
    mark = hashlib.sha256(content).hexdigest()
    project_id = (fam_open.parse(place["project"]["uri"]) or {}).get("id")
    upload = call_tool("atlas", "atlas_file_upload", {
        "project_id": project_id, "upload_id": f"shannon:{item['id']}:{mark[:32]}", "size": len(content), "offset": 0,
        "name": f"{bom.slug(item['name']) or 'design'}-components-r{item['ref']['revision']}.csv",
        "data": base64.b64encode(content).decode()}, timeout_s=15)
    file = (upload.get("data") or {}).get("file") or {}
    if not upload["ok"] or not file.get("uri") or not file.get("revision"):
        return failed("", upload.get("kind") or "table_unavailable", True, app="atlas", error=upload.get("error") or "")
    table = {"file": {"uri": file["uri"], "revision": file["revision"]}, "mime": "text/csv", "sha256": mark, "size_bytes": len(content)}
    return _send(item, "register_design_table", "atlas", "register_design_table",
                 {"table": table, "design": item["ref"], "columns": bom.table_columns()}, place)


def build_enclosure(kind: str, key: str, request: EnclosureBuild) -> dict:
    """Make the case and its lid in the 3D studio and attach the case to the record."""
    item = source(kind, key, request.revision)
    spec = service.enclosure(item["design"], request.wall, request.clearance, request.cable_hole)
    if spec["status"] != "ok":
        return spec
    configure()
    size = {"wall": request.wall, "clearance": request.clearance, "cable_hole": request.cable_hole}
    identity = library.digest({"action": "build_enclosure", "origin": item["ref"], **size})
    request_id = "shannon:" + identity
    arguments = library.encoded({"payload": size})
    earlier = library.rows("SELECT response FROM sent WHERE request_id=?", (request_id,))
    progress = json.loads(earlier[0]["response"]) if earlier and earlier[0]["response"] else {}
    if progress.get("status") == "done":
        return progress
    models = progress.get("models") or {}
    for name in ("enclosure", "lid"):
        if name in models:
            continue
        made = call_tool("vulcan", "cad_from_text", {"spec": spec[name]}, timeout_s=60)
        data = made.get("data") if made["ok"] else None
        if not isinstance(data, dict) or not data.get("id"):
            answer = failed(request_id, made.get("kind") or "model_unavailable", True, app="vulcan",
                            error=made.get("error") or "", models=models)
            break
        models[name] = {"uri": data.get("ref") or f"hoard://vulcan/model/{data['id']}", "revision": "1"}
    else:
        place = {"project": plain(request.project) or item["ref"], "scope": request.scope or {"sphere": "personal"}}
        attached = attach_enclosure(EnclosureDelivery(
            v=1, request_id=request_id, flow_id=f"shannon:{item['id']}", origin=item["ref"], **place,
            payload={"design": item["ref"], "model": models["enclosure"], "unit": "mm"}))
        answer = attached | {"outputs": list(models.values())} if attached["status"] == "done" else attached
    with library.writer() as db:
        db.execute("INSERT INTO sent VALUES (?,?,?,?,?,?) ON CONFLICT(request_id) DO UPDATE SET response=excluded.response",
                   (request_id, item["ref"]["uri"], "build_enclosure", library.now(), arguments, library.encoded(answer)))
    return answer


def design_choices(query: str = "", limit: int = 30) -> dict:
    """Saved designs and records by name, as references another app can attach to."""
    words = [word.casefold() for word in query.split()]
    choices = [{"kind": "design", "name": row["name"], "saved": row["updated"],
                "ref": {"uri": row["uri"], "revision": row["revision"]}} for row in library.designs(query, limit)]
    for row in service.records(400):
        if len(choices) >= limit:
            break
        name = str(row.get("name") or "")
        if all(word in name.casefold() for word in words):
            try:
                saved = service.record(row["id"])
            except (KeyError, OSError, ValueError):
                continue
            choices.append({"kind": "record", "record_kind": row["kind"], "name": name, "saved": row["created"],
                            "ref": {"uri": row["uri"], "revision": record_revision(saved)}})
    return {"ok": True, "designs": choices}


# ---------- central memory ----------
def publish(kind: str, key: str) -> dict:
    """Put a saved design or check in central memory: its name, address and what was found."""
    item = source(kind, key)
    if item["private"]:
        return {"ok": False, "kind": "private"}
    listing = bom.component_list(item["design"])
    facts = [f"{len(listing['lines'])} components, {len(listing['nets'])} nets"]
    facts += [f"{', '.join(group['refs'])}: {group['description']}" for group in listing["groups"]]
    meta: dict[str, Any] = {"components": len(listing["lines"]), "revision": item["ref"]["revision"]}
    if kind == "record":
        record = service.record(key)
        output = record.get("output") or {}
        meta |= {name: output[name] for name in ("verdict", "errors", "warnings") if output.get(name) is not None}
        meta["check"] = record["kind"]
        facts += [f"{issue['code']}: {issue['message']}" for issue in (output.get("issues") or [])[:20]]
    configure()
    answer = fam_know.remember({"uri": item["ref"]["uri"], "kind": kind, "title": item["name"], "text": "\n".join(facts),
                                "scope": {"sphere": "personal"}, "by_app": "shannon", "meta": meta},
                               idempotency_key=f"{item['ref']['uri']}@{item['ref']['revision']}", timeout_s=6.0)
    return {name: answer[name] for name in ("ok", "kind", "queued") if name in answer} | {"uri": item["ref"]["uri"]}
