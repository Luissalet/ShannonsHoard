"""Designs and saved studies as things the rest of the family can see, take and convert."""
from __future__ import annotations

from html import escape
import json

from . import bom, library, service
from .design import DesignError
from .hoard_link import fam_materials as fm
from .phrases import es

KINDS = {"check": "Comprobación", "sensor": "Estudio del sensor", "measurements": "Medidas de la placa", "enclosure": "Caja recibida"}
VERDICTS = {"clean": "sin fallos", "errors": "con errores", "warnings": "con avisos", "pass": "pasa", "fail": "no pasa"}


def _record_summary(record) -> str:
    out = record.get("output") or {}
    text = KINDS.get(record["kind"], record["kind"])
    verdict = VERDICTS.get(out.get("verdict"), out.get("verdict"))
    if out.get("errors"):
        verdict = f"{out['errors']} errores"
    return f"{text}, {verdict}" if verdict else text


def things(q):
    found = []
    if q.wants("design"):
        try:
            rows = [library.design(q.id)] if q.id else library.designs(limit=1000 if q.text else q.limit)
        except KeyError:
            rows = []
        for row in rows:
            count = len(row["design"]["components"]) if "design" in row else row["components"]
            found.append(fm.thing("design", row["id"], row["name"], created=row["created"], updated=row["updated"], revision=row.get("latest") or row["revision"],
                                  summary=f"{count} componentes, revisión {row.get('latest') or row['revision']}"))
    if q.wants("record"):
        try:
            rows = [service.record(q.id)] if q.id else service.records(400 if q.text else min(q.limit, 200))
        except (KeyError, ValueError):
            rows = []
        for row in rows:
            name = row.get("name") or "Diseño sin nombre"
            found.append(fm.thing("record", row["id"], f"{name}, {KINDS.get(row['kind'], row['kind']).lower()}", created=row["created"], updated=row["created"], revision=row["id"][-12:],
                                  summary=_record_summary(row) if "output" in row else KINDS.get(row["kind"], row["kind"])))
    return found


def _order(names):
    import re
    def rank(name):
        return 2 if re.fullmatch(r"(?i)gnd|0|vss|agnd", name) else 0 if re.match(r"(?i)\+|v(cc|dd|in|sys)|\d+v", name) else 1
    return sorted(names, key=rank)


def wiring(listing) -> str:
    """The wiring map: a column per part, a rail per net."""
    nets = _order(listing["nets"])
    left, top, rail = 118, 58, 26
    y = {net: top + 34 + index * rail for index, net in enumerate(nets)}
    x, columns = left, []
    for line in listing["lines"]:
        pitch = max([24, *(min(len(pin["pin"]), 7) * 6 + 4 for pin in line["connections"])])
        width = max(len(line["connections"]) * pitch + 14, 64)
        columns.append((line, x, width, pitch))
        x += width + 10
    height, width = top + 34 + len(nets) * rail, x + 4
    cut = lambda text, size: text if len(text) <= size else text[:size - 1] + "…"
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Radio Canada,Segoe UI,sans-serif" font-size="11">'
           f'<rect width="{width}" height="{height}" fill="#262625"/>']
    for net in nets:
        out.append(f'<path d="M{left - 8} {y[net]}H{width - 4}" stroke="#fff" stroke-opacity=".22" stroke-width="1.5"/><text x="{left - 14}" y="{y[net] + 4}" text-anchor="end" fill="#c2c1bd">{escape(cut(net, 14))}</text>')
    for line, at, wide, pitch in columns:
        middle = at + wide / 2
        for index, pin in enumerate(line["connections"]):
            px = middle + (index - (len(line["connections"]) - 1) / 2) * pitch
            out.append(f'<path d="M{px:.1f} {top}V{y[pin["net"]]}" stroke="#acaba7" stroke-width="1.5"/><circle cx="{px:.1f}" cy="{y[pin["net"]]}" r="4" fill="#ecb84f"/>'
                       f'<text x="{px + 3:.1f}" y="{top + 13}" fill="#acaba7">{escape(cut(pin["pin"], 7))}</text>')
        out.append(f'<rect x="{at}" y="10" width="{wide}" height="{top - 10}" rx="3" fill="#3a3a39"/><text x="{middle}" y="30" text-anchor="middle" font-size="13" font-weight="600" fill="#ecebe8">{escape(line["line_id"])}</text>'
                   f'<text x="{middle}" y="47" text-anchor="middle" fill="#c2c1bd">{escape(cut(line["description"], int(wide // 6)))}</text>')
    return "".join(out) + "</svg>"


def _drawing(design, key):
    folder = service.data_dir() / "previews"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{key}.svg"
    if not path.is_file():
        path.write_text(wiring(bom.component_list(design)), encoding="utf-8")
    return path


def _facts(*rows):
    return fm.facts([{"label": {"es": spanish, "en": english}, "value": str(value)} for spanish, english, value in rows if value not in (None, "")])


def _load(ref):
    if ref.kind == "design":
        saved = library.design(ref.id)
        return saved["design"], f"design-{ref.id}-{saved['revision']}", None
    record = service.record(ref.id)
    return record["design"], f"record-{ref.id}", record


def preview(ref):
    try:
        design, key, record = _load(ref)
    except (KeyError, ValueError):
        return None
    blocks = []
    try:
        listing = bom.component_list(design)
        blocks.append(fm.image(_drawing(design, key), alt="Mapa de conexiones"))
    except DesignError:
        listing = None
    if record:
        out = record.get("output") or {}
        issues = [["Error" if issue["level"] == "error" else "Aviso", issue.get("message_es") or es(issue["message"])] for issue in out.get("issues") or []]
        accuracy = out.get("accuracy") or {}
        blocks.insert(0, _facts(("Resultado", "Result", _record_summary(record)), ("Precisión pedida", "Accuracy wanted", f"±{accuracy['target']:g}" if accuracy.get("target") else ""),
                                ("Se cumple de", "Met from", f"{accuracy['met_from']:g} a {accuracy['met_to']:g}" if accuracy.get("met_from") is not None else "")))
        if issues:
            blocks.insert(1, fm.table(["", "Hallazgo"], issues[:50], total=len(issues)))
        if out.get("results"):
            blocks.insert(1, fm.table(["Punto", "Código medio", "Banda", ""], [[row["value"], row.get("mean_code"), "–".join(map(str, row["band"])) if row.get("band") else "", VERDICTS.get(row["verdict"], row["verdict"])] for row in out["results"]]))
    if listing:
        rows = [[f"{group['quantity']:g}", group["description"], ", ".join(group["refs"])] for group in listing["groups"]]
        blocks.append(fm.table(["Cantidad", "Pieza", "Referencias"], rows[:50], total=len(rows)))
    return blocks


def report(record) -> str:
    out = record.get("output") or {}
    lines = [f"# {record.get('name') or 'Diseño sin nombre'}", "", f"{_record_summary(record)}. {record['created'][:10]}.", ""]
    for issue in out.get("issues") or []:
        lines.append(f"- **{'Error' if issue['level'] == 'error' else 'Aviso'}**: {issue.get('message_es') or es(issue['message'])}")
    if out.get("power"):
        lines += ["", "| Fuente | Red | Carga | Límite |", "| --- | --- | --- | --- |"]
        lines += [f"| {row.get('regulator') or row.get('source')} | {row['rail']} | {row['load_ma']:.0f} mA | {f'''{row['max_ma']:.0f} mA''' if row.get('max_ma') else ''} |" for row in out["power"]]
    accuracy = out.get("accuracy") or {}
    if accuracy.get("target"):
        where = f"de {accuracy['met_from']:g} a {accuracy['met_to']:g} {out.get('unit') or ''}" if accuracy.get("met_from") is not None else "en ningún punto"
        lines += ["", f"Precisión de ±{accuracy['target']:g} {out.get('unit') or ''}: se cumple {where}."]
    for row in out.get("results") or []:
        lines.append(f"- {row['value']:g}: código medio {row.get('mean_code')}, {VERDICTS.get(row['verdict'], row['verdict'])}")
    if out.get("assumptions"):
        lines += ["", "## Supuestos", "", *(f"- {es(text)}" for text in out["assumptions"])]
    return "\n".join(lines) + "\n"


def material(ref, type):
    try:
        design, key, record = _load(ref)
    except (KeyError, ValueError):
        return None
    if type == "data/json":
        return fm.data(record["output"] if record else design, title=design.get("name"))
    if type == "table/csv":
        return fm.content(bom.table_csv(bom.component_list(design)).decode("utf-8"), type)
    if type == "image/svg":
        return fm.file(_drawing(design, key), type)
    if type == "text/markdown" and record:
        return fm.content(report(record), type)
    return None


def install(app):
    fm.install_fastapi(app, "shannon", things=things, preview=preview, material=material)
