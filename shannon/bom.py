"""Component list of a design: one line per reference, with the part it needs,
the pins it connects and a stable key that identifies equivalent parts.

A partly imported netlist is listed too: a value nobody has given yet is
reported in ``missing`` and the rest of the line is kept."""
from __future__ import annotations

import csv
import io
import math
import re
import unicodedata

from .design import DesignError, parse_value
from .parts import MCUS, REGULATORS

UNIT = "pcs"
VALUE_UNITS = {"resistor": "ohm", "ntc": "ohm", "capacitor": "F", "led": "V", "source": "V", "regulator": "V"}
VALUE_FIELDS = {"resistor": "value", "capacitor": "value", "ntc": "r25", "led": "vf", "source": "voltage", "regulator": "vout"}
TOLERANCES = {"resistor": 0.05, "capacitor": 0.2, "ntc": 0.01, "source": 0.05}
COLUMNS = (
    ("line_id", "text", None), ("quantity", "integer", UNIT), ("unit", "text", None), ("kind", "text", None),
    ("description", "text", None), ("value", "number", None), ("value_unit", "text", None),
    ("tolerance", "number", "fraction"), ("beta", "number", "K"), ("part", "text", None), ("package", "text", None),
    ("part_uri", "text", None), ("connections", "text", None), ("fitted", "boolean", None),
    ("design_uri", "text", None), ("design_revision", "text", None),
)
_PREFIXES = ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p"))


def engineering(value: float) -> str:
    """4700 -> '4.7k', 1e-7 -> '100n'."""
    if not value:
        return "0"
    for scale, prefix in _PREFIXES:
        if abs(value) >= scale * 0.9999999:
            return f"{value / scale:.6g}{prefix}"
    return f"{value:.6g}"


def slug(text) -> str:
    plain = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9.]+", "-", plain).strip("-.")


def _number(component: dict, field: str, missing: list):
    raw = component.get(field)
    if raw is None or raw == "":
        missing.append(field)
        return None
    try:
        value = parse_value(raw)
    except DesignError:
        missing.append(field)
        return None
    return value if math.isfinite(value) else None


def _connections(design: dict) -> dict:
    """{ref: [{pin, net}]} in the order the nets name them."""
    out: dict[str, list] = {}
    nets = design.get("nets")
    for name, members in (nets.items() if isinstance(nets, dict) else ()):
        for member in members if isinstance(members, list) else ():
            if isinstance(member, str):
                ref, _, pin = member.partition(".")
            elif isinstance(member, (list, tuple)) and len(member) >= 2:
                ref, pin = str(member[0]), str(member[1])
            else:
                continue
            out.setdefault(ref, []).append({"pin": pin, "net": str(name)})
    return out


def part_uri(key: str) -> str:
    return f"hoard://shannon/component/{key}"


def _line(component: dict, connections: list) -> dict:
    ref, kind = str(component.get("ref") or ""), str(component.get("kind") or "")
    missing: list[str] = []
    field = VALUE_FIELDS.get(kind)
    part = component.get("part") or component.get("mpn")
    value = None
    if kind == "led":
        value = _number({"vf": component.get("vf", 2.0)}, "vf", missing)
    elif kind == "regulator":
        known = REGULATORS.get(part or "", {})
        value = _number({"vout": component.get("vout", known.get("vout"))}, "vout", missing)
    elif field:
        value = _number(component, field, missing)
    beta = _number(component, "beta", missing) if kind == "ntc" else None
    tolerance = component.get("tolerance", TOLERANCES.get(kind))
    tolerance = float(tolerance) if isinstance(tolerance, (int, float)) and not isinstance(tolerance, bool) else None
    unit = VALUE_UNITS.get(kind)
    symbol = {"ohm": "Ω"}.get(unit, unit)
    percent = f"±{tolerance * 100:g} %" if tolerance is not None and kind != "source" else ""
    amount = f"{engineering(value)}{symbol}" if value is not None and kind in ("resistor", "capacitor", "ntc") else (
        f"{value:g} V" if value is not None else "")
    package, label = component.get("package"), component.get("label")
    pins = component.get("pins") if isinstance(component.get("pins"), list) else []

    if kind == "mcu":
        description, stem = MCUS.get(part, {}).get("label") or str(part or ref), ["mcu", part or ref]
        if not part:
            missing.append("part")
    elif kind == "regulator":
        description = REGULATORS.get(part or "", {}).get("label") or " ".join(x for x in (str(part or label or ""), amount) if x)
        stem = ["regulator", part or label, None if part in REGULATORS else amount]
    elif kind == "ntc":
        description = " ".join(x for x in ("NTC", amount, f"B{beta:g}" if beta else "", percent) if x)
        stem = ["ntc", engineering(value) if value is not None else None, f"b{beta:g}" if beta else None,
                f"{tolerance * 100:g}pct" if tolerance is not None else None]
    elif kind in ("resistor", "capacitor"):
        description = " ".join(x for x in (amount, percent) if x)
        stem = [kind, engineering(value) if value is not None else None,
                f"{tolerance * 100:g}pct" if tolerance is not None else None]
    elif kind == "led":
        description, stem = f"LED Vf {amount}".strip(), ["led", component.get("color"), amount.replace(" ", "")]
    elif kind == "connector":
        description, stem = f"{len(pins)} pins" + (f" · {label}" if label else ""), ["connector", f"{len(pins)}p"]
    elif kind == "source":
        description, stem = str(label or amount), ["source", amount.replace(" ", "")]
    else:
        description, stem = str(label or part or kind), [kind or "part", label or part or ref]
    if component.get("mpn"):
        stem = ["part", component["mpn"]]
        description = " · ".join(x for x in (str(component["mpn"]), description) if x)
    if package:
        stem.append(package)
        description += f" · {package}"
    if missing:                     # an unknown value is a part of its own, never grouped with a known one
        stem.append("unspecified-" + ref)
    key = "-".join(filter(None, (slug(piece) for piece in stem if piece)))
    return {"line_id": ref, "quantity": 1, "unit": UNIT, "kind": kind, "description": description or kind,
            "value": value, "value_unit": unit if value is not None else None, "tolerance": tolerance, "beta": beta,
            "part": part, "package": package, "label": label, "part_key": key, "part_uri": part_uri(key),
            "connections": connections, "fitted": kind != "source", "missing": missing}


def component_list(design: dict) -> dict:
    """Lines in design order plus equivalent parts grouped with their references and total."""
    if not isinstance(design, dict):
        raise DesignError("design must be an object")
    components = [c for c in design.get("components") or [] if isinstance(c, dict)]
    if not components:
        raise DesignError("the design has no components")
    connections = _connections(design)
    lines, seen = [], set()
    for component in components:
        ref = str(component.get("ref") or "")
        if not ref or ref in seen:
            raise DesignError(f"component refs must be unique and non-empty (got '{ref}')")
        seen.add(ref)
        lines.append(_line(component, connections.get(ref, [])))
    groups: dict[str, dict] = {}
    for line in lines:
        group = groups.setdefault(line["part_key"], {
            **{key: line[key] for key in ("part_key", "part_uri", "kind", "description", "value", "value_unit",
                                          "tolerance", "unit", "fitted", "missing")},
            "refs": [], "quantity": 0})
        group["refs"].append(line["line_id"])
        group["quantity"] += line["quantity"]
    nets = {name: [f"{line['line_id']}.{pin['pin']}" for line in lines for pin in line["connections"] if pin["net"] == name]
            for name in (design.get("nets") or {})}
    return {"name": str(design.get("name") or "unnamed design"), "lines": lines, "groups": list(groups.values()),
            "nets": nets, "total": sum(line["quantity"] for line in lines if line["fitted"]), "unit": UNIT,
            "incomplete": [line["line_id"] for line in lines if line["missing"]]}


def table_csv(listing: dict, source: dict | None = None) -> bytes:
    """One row per reference. ``source`` is the family reference of the design."""
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([name for name, _, _ in COLUMNS])
    source = source or {}
    for line in listing["lines"]:
        row = {**line, "connections": " ".join(f"{pin['pin']}={pin['net']}" for pin in line["connections"]),
               "fitted": str(line["fitted"]).lower(), "design_uri": source.get("uri"), "design_revision": source.get("revision")}
        writer.writerow(["" if row.get(name) is None else row[name] for name, _, _ in COLUMNS])
    return stream.getvalue().encode("utf-8")


def table_columns() -> list[dict]:
    return [{"name": name, "type": kind, **({"unit": unit} if unit else {})} for name, kind, unit in COLUMNS]
