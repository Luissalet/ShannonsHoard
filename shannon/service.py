"""Operations shared by the HTTP API and the MCP server; reports are stored
with the exact design they were computed from."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import os
import pathlib
import re
import uuid

from . import analysis, examples, kicad
from .design import DesignError, validate
from .phrases import es
from .hoard_link.atomic import write_text_atomic
from .parts import MCUS, REGULATORS

VERSION = "0.2.0"
MAX_NETLIST_CHARS = 5_000_000


def data_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("SHANNON_DATA") or pathlib.Path(__file__).resolve().parent.parent / "data")


def _public(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def record_uri(record_id: str) -> str:
    return f"hoard://shannon/record/{record_id}"


def save_record(kind, design, out):
    stamp = dt.datetime.now(dt.timezone.utc)
    digest = hashlib.sha256(json.dumps(design, sort_keys=True, default=str).encode()).hexdigest()[:8]
    rid = f"{stamp:%Y%m%d-%H%M%S}-{kind}-{digest}-{uuid.uuid4().hex}"
    rec = {"id": rid, "kind": kind, "name": design.get("name"), "created": stamp.isoformat(timespec="seconds"),
           "version": VERSION, "design": design, "output": out}
    target = data_dir() / "records" / f"{rid}.json"
    write_text_atomic(target, json.dumps(rec, ensure_ascii=False, indent=1, default=str))
    return rid


def _guard(fn):
    try:
        return fn()
    except DesignError as e:
        return {"status": "needs-input" if e.questions else "invalid", "error": str(e), "questions": e.questions,
                "error_es": es(str(e)), "questions_es": [es(question) for question in e.questions]}


def parts():
    return {"boards": MCUS, "regulators": REGULATORS}


def example_list():
    return [item | {"uri": f"hoard://shannon/example/{item['id']}"} for item in examples.listing()]


def example(example_id: str):
    base, _, variant = example_id.partition(":")
    if base != "machine_sensor" or (":" in example_id and not variant):
        raise KeyError(example_id)
    return examples.get(variant or None)


def assumptions(d):
    notes = ["DC model: capacitors open, MCU inputs high impedance, LEDs handled by the power budget; no transients, noise or self-heating.",
             "Tolerances are spread uniformly inside each band for the Monte Carlo study; the worst case puts every one at an end.",
             "Pin data and part values are nominal datasheet figures; a simulation does not prove how a real board behaves and nothing here certifies compliance."]
    for ref, c in d["_refs"].items():
        if c["kind"] == "mcu":
            notes.append(f"{ref}: {MCUS[c['part']]['label']}. {MCUS[c['part']]['notes']}")
    return notes


def check(design: dict, save: bool = True):
    def go():
        d = validate(design)
        issues = analysis.connectivity(d)
        if not any(i["code"] in ("unknown-ref", "unknown-pin", "no-ground", "mcu-ground-unwired") for i in issues):
            e, rep = analysis.electrical(d)
            issues += e
        else:
            rep = {}
        f, fwrep = analysis.firmware_checks(d)
        issues += f
        errors = [i for i in issues if i["level"] == "error"]
        issues = [{**i, "message_es": es(i["message"])} for i in issues]
        out = {"status": "checked", "verdict": "errors" if errors else ("warnings" if issues else "clean"),
               "errors": len(errors), "warnings": len(issues) - len(errors), "issues": issues,
               "operating_point": rep.get("operating_point"), "power": rep.get("power"), "leds": rep.get("leds"),
               "firmware": {"uses": fwrep["parsed"]["uses"], "wifi": fwrep["parsed"]["wifi"],
                            "adc_resolution": fwrep["parsed"]["adc_resolution"]} if fwrep else None,
               "assumptions": assumptions(d), "assumptions_es": [es(a) for a in assumptions(d)]}
        if save:
            out["record_id"] = save_record("check", design, out)
            out["record_uri"] = record_uri(out["record_id"])
        return out
    return _guard(go)


def sensor(design: dict, samples: int = 2000, seed: int = 7, save: bool = True):
    def go():
        d = validate(design)
        if not 100 <= samples <= 20000:
            raise DesignError("samples must be between 100 and 20000")
        ch = analysis.sensor_chain(d, samples, seed)
        ch["test_plan"] = analysis.test_plan(d, ch)
        ch["test_plan"]["note_es"] = es(ch["test_plan"]["note"])
        ch["status"] = "solved"
        ch["assumptions"] = assumptions(d)
        if save:
            out = {k: v for k, v in ch.items() if k != "rows"} | {"rows_kept": len(ch["rows"])}
            ch["record_id"] = save_record("sensor", design, out)
            ch["record_uri"] = record_uri(ch["record_id"])
        return ch
    return _guard(go)


def firmware_header(design: dict):
    def go():
        d = validate(design)
        ch = analysis.sensor_chain(d, 200)
        return {"status": "ok", "header": ch["firmware_table"]["header"], "points": ch["firmware_table"]["points"],
                "round_trip_max_error": ch["firmware_table"]["round_trip_max_error"]}
    return _guard(go)


def measurements(design: dict, readings: list[dict], noise_lsb: int = 4, save: bool = True):
    def go():
        d = validate(design)
        ch = analysis.sensor_chain(d)
        plan = analysis.test_plan(d, ch, noise_lsb=noise_lsb)
        out = analysis.evaluate_measurements(plan, readings, ch["adc_bits"])
        out["plan"] = plan
        out["status"] = "evaluated"
        if save:
            out["record_id"] = save_record("measurements", design, out | {"readings": readings})
            out["record_uri"] = record_uri(out["record_id"])
        return out
    return _guard(go)


def measurement_template(design: dict, noise_lsb: int = 4):
    """A CSV with the test points of the design and empty columns for the readings."""
    def go():
        d = validate(design)
        plan = analysis.test_plan(d, analysis.sensor_chain(d), noise_lsb=noise_lsb)
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(["value", "unit", "how", "expected_code", "accept_min", "accept_max", "reading_1", "reading_2", "reading_3"])
        for point in plan["points"]:
            writer.writerow([f"{point['value']:g}", d["sensor"].get("unit", ""), point["how"], point["expected_code"],
                             point["accept_min"], point["accept_max"], "", "", ""])
        return {"status": "ok", "csv": stream.getvalue(), "points": plan["points"]}
    return _guard(go)


def read_measurements(text: str) -> list[dict]:
    """Readings from the filled template, or from any CSV with a ``value`` column and one or more reading columns.
    Commas, semicolons and tabs separate; a decimal comma is accepted when the separator is another sign."""
    text = text.lstrip("\ufeff")
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = max(";\t,", key=first.count)
    if not first.count(delimiter):
        raise DesignError("the CSV needs a 'value' column and at least one reading column")

    def number(cell: str) -> float:
        cell = cell.strip()
        try:
            return float(cell.replace(",", ".") if delimiter != "," else cell)
        except ValueError:
            raise DesignError(f"cannot read '{cell}' in the measurements") from None

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    names = {str(name or "").strip().casefold(): name for name in reader.fieldnames or []}
    value = names.get("value") or names.get("valor")
    columns = [name for key, name in names.items() if key.startswith(("reading", "code", "lectura", "codigo", "código"))]
    if value is None or not columns:
        raise DesignError("the CSV needs a 'value' column and at least one reading column")
    readings: dict[float, list] = {}
    for row in reader:
        codes = [number(row[name]) for name in columns if (row.get(name) or "").strip()]
        if codes:
            readings.setdefault(number(row[value] or ""), []).extend(codes)
    if not readings:
        raise DesignError("the CSV has no readings")
    return [{"value": point, "codes": codes} for point, codes in readings.items()]


def measurements_csv(design: dict, text: str, noise_lsb: int = 4, save: bool = True):
    return _guard(lambda: measurements(design, read_measurements(text), noise_lsb, save))


def enclosure(design: dict, wall: float = 2.0, clearance: float = 1.5, cable_hole: float = 6.0):
    def go():
        d = validate(design)
        out = analysis.enclosure_spec(d, None, wall, clearance, cable_hole)
        out["status"], out["note_es"] = "ok", es(out["note"])
        return out
    return _guard(go)


def import_kicad(text: str, name: str = "KiCad netlist", supplies=None):
    if len(text) > MAX_NETLIST_CHARS:
        return {"status": "invalid", "code": "netlist-too-large",
                "error": f"netlist must contain at most {MAX_NETLIST_CHARS:,} characters", "questions": []}

    def go():
        out = kicad.to_design(text, name, supplies)
        out["status"] = "needs-input" if out["questions"] else "imported"
        return out
    return _guard(go)


def records(limit: int = 100):
    out = []
    for f in sorted((data_dir() / "records").glob("*.json"), reverse=True)[:limit]:
        try:
            rec = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(rec, dict) or rec.get("id") != f.stem:
            continue
        out.append({k: rec.get(k) for k in ("id", "kind", "name", "created")} | {"uri": record_uri(rec["id"])})
    return out


def record(record_id: str):
    if not re.fullmatch(r"[0-9A-Za-z_-]{1,80}", record_id or ""):
        raise KeyError(record_id)
    f = data_dir() / "records" / f"{record_id}.json"
    try:
        rec = json.loads(f.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise KeyError(record_id) from None
    if not isinstance(rec, dict) or rec.get("id") != record_id:
        raise ValueError("invalid record")
    return rec | {"uri": record_uri(record_id), "private": private_record(rec)}


def delete_record(record_id: str) -> dict:
    """Remove a saved check or study, with the enclosures attached to it."""
    from . import library

    if not re.fullmatch(r"[0-9A-Za-z_-]{1,80}", record_id or ""):
        raise KeyError(record_id)
    try:
        (data_dir() / "records" / f"{record_id}.json").unlink()
    except FileNotFoundError:
        raise KeyError(record_id) from None
    library.forget_record(record_id)
    return {"status": "deleted", "uri": record_uri(record_id)}


def private_record(rec: dict) -> bool:
    design = rec.get("design")
    return rec.get("private") is True or (isinstance(design, dict) and design.get("private") is True)
