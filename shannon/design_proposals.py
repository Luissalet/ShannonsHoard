"""Changes an agent proposes to a saved design: a value, a pin, a part, a line of firmware."""
from __future__ import annotations

from . import library
from .design import DesignError
from .hoard_link import fam_proposals
from .hoard_link.agentkit import AppError

FIELDS = {"value": "valor", "tolerance": "tolerancia", "label": "etiqueta", "part": "modelo", "voltage": "tensión", "max_ma": "límite de corriente", "r25": "resistencia a 25 °C",
          "beta": "beta", "vf": "caída del LED", "pins": "patillas", "@after": "orden"}
PLACES = {"name": "Nombre", "sensor": "Sensor", "board": "Placa", "firmware": "Firmware"}


def as_document(design: dict) -> dict:
    return {**design, "components": [{"id": str(part.get("ref")), **{key: value for key, value in part.items() if key != "ref"}} for part in design["components"]]}


def as_design(document: dict) -> dict:
    return {**document, "components": [{"ref": part["id"], **{key: value for key, value in part.items() if key != "id"}} for part in document["components"]]}


def load(_ctx, key):
    try:
        return as_document(library.design(key)["design"])
    except KeyError:
        return None


def apply(_ctx, ref, value):
    document = load(None, ref.id)
    missing = value is fam_proposals.MISSING
    parts = ref.parts
    if parts[0] == "components" and (len(parts) == 2 or parts[-1] == "@after"):
        own = next((part for part in document["components"] if part["id"] == parts[1]), None)
        rest = [part for part in document["components"] if part["id"] != parts[1]]
        if len(parts) == 3 or not missing:
            before = value if len(parts) == 3 else ref.after
            place = next((index + 1 for index, part in enumerate(rest) if part["id"] == before), 0 if before is None else len(rest))
            rest.insert(place, own if len(parts) == 3 else value)
        document["components"] = rest
    else:
        node = document
        for part in parts[:-1]:
            node = next(item for item in node if item.get("id") == part) if isinstance(node, list) else node.setdefault(part, {})
        if missing:
            node.pop(parts[-1], None)
        else:
            node[parts[-1]] = value
    try:
        library.save(as_design(document), ref.id)
    except DesignError as error:
        raise AppError("invalid", str(error)) from None


def label(_doc, path):
    parts = fam_proposals.split_path(path)
    if parts[0] == "components" and len(parts) > 1:
        return parts[1] + (f", {FIELDS.get(parts[2], parts[2])}" if len(parts) > 2 else "")
    if parts[0] == "nets" and len(parts) > 1:
        return f"Red {parts[1]}"
    return PLACES.get(parts[0], parts[0]) + (f", {', '.join(parts[1:])}" if len(parts) > 1 else "")


def path_of(place: str) -> str:
    return fam_proposals.join_path(place)


proposals = None


def create():
    from . import service
    store = fam_proposals.Proposals(service.data_dir(), app="shannon", ctx=lambda: None, sandbox=lambda _ctx: library.sandbox())
    store.kind("design", load=load, apply=apply, label=label, title=lambda _ctx, key: library.design(key)["name"], url=lambda key, _path: f"/?design={key}")
    return store


def wire(store, call):
    store.tools(call=lambda _ctx, name, arguments: call(name, arguments), rehearse={"shannon_save_design", "shannon_edit_design", "shannon_designs"},
                covers={"designs", "design_revisions"})
