"""What changed between two designs: parts, wiring, supply, sensor and firmware,
with the electrical verdict of each one."""
from __future__ import annotations

import difflib

from . import bom, service
from .design import DesignError

PART_FIELDS = ("kind", "description", "value", "value_unit", "tolerance", "beta", "part", "package", "label")
_MISSING = object()


def _leaves(value, path: str = ""):
    if isinstance(value, dict):
        for key in value:
            yield from _leaves(value[key], f"{path}.{key}" if path else str(key))
    elif isinstance(value, list) and any(isinstance(item, (dict, list)) for item in value):
        for index, item in enumerate(value):
            yield from _leaves(item, f"{path}[{index}]")
    else:
        yield path, value


def _fields(before, after) -> list[dict]:
    left, right = dict(_leaves(before or {})), dict(_leaves(after or {}))
    return [{"field": key, "before": left.get(key), "after": right.get(key)}
            for key in dict.fromkeys([*left, *right]) if left.get(key, _MISSING) != right.get(key, _MISSING)]


def _verdict(design: dict) -> dict:
    result = service.check(design, save=False)
    if result["status"] != "checked":
        return {"status": result["status"], "questions": result.get("questions") or [], "error": result.get("error")}
    return {key: result[key] for key in ("status", "verdict", "errors", "warnings", "issues")}


def compare(before: dict, after: dict) -> dict:
    """``before`` and ``after`` are designs. Neither is saved."""
    left, right = bom.component_list(before), bom.component_list(after)
    old, new = ({line["line_id"]: line for line in listing["lines"]} for listing in (left, right))
    changed = []
    for ref in old:
        if ref not in new:
            continue
        fields = [{"field": key, "before": old[ref][key], "after": new[ref][key]}
                  for key in PART_FIELDS if old[ref][key] != new[ref][key]]
        if fields:
            changed.append({"ref": ref, "fields": fields})

    def wiring(lines):
        pins = {}
        for ref, line in lines.items():
            for pin in line["connections"]:
                pins.setdefault(f"{ref}.{pin['pin']}", []).append(pin["net"])
        return pins

    from_pins, to_pins = wiring(old), wiring(new)
    moved = [{"pin": pin, "before": from_pins.get(pin, []), "after": to_pins.get(pin, [])}
             for pin in dict.fromkeys([*from_pins, *to_pins]) if sorted(from_pins.get(pin, [])) != sorted(to_pins.get(pin, []))]
    sensor = _fields(before.get("sensor"), after.get("sensor"))
    board = _fields(before.get("board"), after.get("board"))
    sources = [str((design.get("firmware") or {}).get("source") or "").splitlines() for design in (before, after)]
    firmware = list(difflib.unified_diff(*sources, lineterm="", n=1))[2:]
    first, second = _verdict(before), _verdict(after)
    codes = [{(issue["code"], issue["message"]) for issue in result.get("issues", [])} for result in (first, second)]
    return {"status": "compared", "before": {"name": left["name"], **first}, "after": {"name": right["name"], **second},
            "added": [{"ref": ref, "description": new[ref]["description"]} for ref in new if ref not in old],
            "removed": [{"ref": ref, "description": old[ref]["description"]} for ref in old if ref not in new],
            "changed": changed, "connections": moved, "sensor": sensor, "board": board, "firmware": firmware,
            "issues_fixed": [{"code": code, "message": message} for code, message in sorted(codes[0] - codes[1])] if codes[1] or second["status"] == "checked" else [],
            "issues_new": [{"code": code, "message": message} for code, message in sorted(codes[1] - codes[0])] if first["status"] == "checked" else [],
            "identical": not any((changed, moved, sensor, board, firmware, set(old) ^ set(new)))}


def resolve(reference) -> tuple[dict, dict | None]:
    """A design given inline, or the address of a saved design, record or example, as ``(design, ref)``."""
    from . import handoffs
    from .hoard_link import fam_open

    if isinstance(reference, dict) and "components" in reference:
        return reference, None
    uri = reference.get("uri") if isinstance(reference, dict) else reference
    revision = reference.get("revision") if isinstance(reference, dict) else None
    address = fam_open.parse(uri) if isinstance(uri, str) else None
    if not address or address["app"] != "shannon":
        raise DesignError("give a design or the address of a saved design, record or example")
    if address["kind"] == "example":
        return service.example(address["id"]), {"uri": address["uri"], "revision": "1"}
    item = handoffs.source(address["kind"], address["id"], revision if address["kind"] == "design" else None)
    return item["design"], item["ref"]


def compare_references(before, after) -> dict:
    left, left_ref = resolve(before)
    right, right_ref = resolve(after)
    result = compare(left, right)
    result["before"]["ref"], result["after"]["ref"] = left_ref, right_ref
    return result
