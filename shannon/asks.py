"""Questions other apps ask of the saved designs: does the board fit, does this firmware match, where is this part used."""
from __future__ import annotations

import pathlib
import re
import struct
import unicodedata

from . import bom, library, service
from .design import DesignError
from .phrases import es


def _both(spanish: str, english: str) -> dict:
    return {"es": spanish, "en": english}


def _answer(verdict: str, spanish: str, english: str, facts=()) -> dict:
    return {"verdict": verdict, "text": _both(spanish, english), "facts": [{"label": _both(*label), "value": value} for label, value in facts]}


def _size(values) -> str:
    return " × ".join(f"{value:g}".replace(".", ",") for value in values) + " mm"


def _spans(vertices) -> tuple[list[float], list[float]]:
    low = [min(point[axis] for point in vertices) for axis in range(3)]
    high = [max(point[axis] for point in vertices) for axis in range(3)]
    return low, high


def read_stl(path: str):
    """Triangles of an STL as a numpy array (n, 3, 3), binary or text."""
    import numpy as np
    data = pathlib.Path(path).read_bytes()
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else 0
    if len(data) == 84 + 50 * count and count:
        rows = np.frombuffer(data, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), offset=84)
        return rows["v"].astype(float)
    found = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
    if not found or len(found) % 3:
        raise DesignError("cannot read value 'STL'")
    return np.array(found, dtype=float).reshape(-1, 3, 3)


def cavity(triangles) -> tuple[list[float], list[float]]:
    """Outside size of a case and the room between its walls, measured with three rays from the middle.

    The rays start at the centre of the box around it; each keeps the nearest wall on either side. A side without a wall
    (an open top) reaches the edge."""
    import numpy as np
    low, high = triangles.reshape(-1, 3).min(axis=0), triangles.reshape(-1, 3).max(axis=0)
    centre = (low + high) / 2 + np.array([.0137, .0071, .0113]) * (high - low)      # off the edges between triangles
    room = []
    for axis in range(3):
        u, v = [other for other in range(3) if other != axis]
        a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
        def side(p, q):
            return (q[:, u] - p[:, u]) * (centre[v] - p[:, v]) - (q[:, v] - p[:, v]) * (centre[u] - p[:, u])
        s1, s2, s3 = side(a, b), side(b, c), side(c, a)
        inside = ((s1 > 0) & (s2 > 0) & (s3 > 0)) | ((s1 < 0) & (s2 < 0) & (s3 < 0))
        total = s1[inside] + s2[inside] + s3[inside]
        at = (s2[inside] * a[inside, axis] + s3[inside] * b[inside, axis] + s1[inside] * c[inside, axis]) / total
        below, above = at[at <= centre[axis]], at[at > centre[axis]]
        solid = len(below) % 2 == 1 and len(above) % 2 == 1                          # the middle is inside the material
        room.append(0.0 if solid else float((above.min() if len(above) else high[axis]) - (below.max() if len(below) else low[axis])))
    return [float(x) for x in high - low], room


def _boards() -> list[dict]:
    boards = []
    for row in library.designs(limit=1000):
        size = library.design(row["id"])["design"].get("board") or {}
        try:
            boards.append({**row, "size": [float(size[key]) for key in ("width_mm", "depth_mm", "height_mm")]})
        except (KeyError, TypeError, ValueError):
            continue
    return boards


def case_fits(path: str, name: str = "", clearance: float = 1.0) -> dict:
    """Which saved boards go inside a case (STL), lying flat and turned either way."""
    outer, room = cavity(read_stl(path))
    boards = _boards()
    facts = [(("Hueco", "Room"), _size([round(value, 1) for value in room])), (("Por fuera", "Outside"), _size([round(value, 1) for value in outer]))]
    if not boards:
        return {"boards": [], "answer": _answer("unknown", "Ningún diseño guardado dice cuánto mide su placa.", "No saved design says how big its board is.", facts)}
    if min(room) <= 0:
        return {"boards": [], "answer": _answer("unknown", "La pieza es maciza en el centro: no tiene hueco donde meter una placa.", "The part is solid in the middle: there is no room for a board.", facts)}
    rows = []
    for board in boards:
        width, depth, height = board["size"]
        flat, up = sorted(room[:2]), sorted((width, depth))
        margin = min(flat[0] - up[0], flat[1] - up[1], room[2] - height)
        rows.append({"id": board["id"], "uri": board["uri"], "name": board["name"], "size_mm": board["size"], "margin_mm": round(margin, 2), "fits": margin >= clearance})
    rows.sort(key=lambda row: (not row["fits"], row["margin_mm"] if row["fits"] else -row["margin_mm"]))
    best = rows[0]
    if best["fits"]:
        more = sum(row["fits"] for row in rows) - 1
        text = (f"Cabe «{best['name']}» con {best['margin_mm']:g} mm de holgura".replace(".", ",") + (f", y {more} más." if more else "."),
                f"“{best['name']}” fits with {best['margin_mm']:g} mm to spare" + (f", and {more} more." if more else "."))
        return {"boards": rows, "answer": _answer("yes", *text, facts)}
    short = abs(best["margin_mm"]) if best["margin_mm"] < 0 else clearance - best["margin_mm"]
    return {"boards": rows, "answer": _answer("no", f"No cabe ninguna placa: a «{best['name']}» le faltan {short:g} mm.".replace(".", ",", 1) if short % 1 else f"No cabe ninguna placa: a «{best['name']}» le faltan {short:g} mm.",
                                                    f"No board fits: “{best['name']}” is {short:g} mm too big.", facts)}


def firmware_fits(source: str, name: str = "") -> dict:
    """Check a sketch against every saved design with one microcontroller and keep the one it agrees with best."""
    rows = []
    for row in library.designs(limit=1000):
        design = library.design(row["id"])["design"]
        result = service.check({**design, "firmware": {"source": source}}, save=False)
        if result.get("status") != "checked" or not result.get("firmware"):
            continue
        own = [issue for issue in result["issues"] if issue["code"].startswith("fw-")]
        rows.append({"id": row["id"], "uri": row["uri"], "name": row["name"], "errors": sum(issue["level"] == "error" for issue in own), "issues": own,
                     "uses": len(result["firmware"]["uses"])})
    rows = [row for row in rows if row["uses"]]
    if not rows:
        return {"designs": [], "answer": _answer("unknown", "No usa patillas que se puedan comparar con un diseño guardado.", "It uses no pins that can be compared with a saved design.")}
    rows.sort(key=lambda row: (row["errors"], len(row["issues"])))
    best = rows[0]
    if not best["errors"]:
        return {"designs": rows, "answer": _answer("yes", f"Encaja con «{best['name']}»: usa las patillas que están conectadas.", f"It matches “{best['name']}”: it uses the pins that are wired.")}
    first = next(issue for issue in best["issues"] if issue["level"] == "error")["message"]
    return {"designs": rows, "answer": _answer("no", f"No encaja con «{best['name']}»: {es(first)}.", f"It does not match “{best['name']}”: {first}.")}


def _words(text: str) -> set[str]:
    plain = "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))
    plain = re.sub(r"(\d)\s+(?=(?:k|m|n|u|p|ohm|w|v|%)\b)", r"\1", plain).replace("ω", "").replace("ohmios", "").replace("ohm", "").replace("±", "")
    return {word.strip(".,()") for word in re.split(r"[\s/_,;]+", plain) if len(word.strip(".,()")) > 1}


SPANISH = {"resistor": {"resistencia", "resistencias"}, "capacitor": {"condensador", "condensadores"}, "ntc": {"termistor", "termistores"}, "led": {"led", "leds"},
           "regulator": {"regulador", "reguladores"}, "mcu": {"placa", "microcontrolador"}, "connector": {"conector", "conectores"}}


def part_uses(name: str) -> dict:
    """Saved designs that need a part, found by how a person names it: «resistencia 10k», «ESP32 DevKit»."""
    wanted = _words(name)
    rows = []
    for row in library.designs(limit=1000):
        try:
            listing = bom.component_list(library.design(row["id"])["design"])
        except DesignError:
            continue
        for group in listing["groups"]:
            known = _words(group["description"]) | {group["kind"]} | SPANISH.get(group["kind"], set())
            shared = wanted & known
            strong = {word for word in shared if any(c.isdigit() for c in word)}
            if strong and len(shared) >= min(2, len(wanted)):
                rows.append({"id": row["id"], "uri": row["uri"], "name": row["name"], "refs": group["refs"], "quantity": group["quantity"], "part": group["description"], "score": len(shared)})
    rows.sort(key=lambda row: -row["score"])
    if not rows:
        return {"uses": [], "answer": _answer("no", "Ningún diseño guardado usa esta pieza.", "No saved design uses this part.")}
    total = sum(row["quantity"] for row in rows)
    names = ", ".join(dict.fromkeys(f"«{row['name']}»" for row in rows[:3]))
    return {"uses": rows, "answer": _answer("yes", f"Hacen falta {total:g} en {names}.", f"{total:g} needed in {names}.", [(("Referencias", "References"), ", ".join(ref for row in rows[:3] for ref in row["refs"]))])}
