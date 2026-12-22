"""Saved designs, with every revision kept, and the family receipts that belong
to them. One SQLite file beside the records; reading never creates it."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import sqlite3
import uuid
from contextlib import closing, contextmanager
from contextvars import ContextVar

from . import service
from .design import DesignError

SCHEMA = """
CREATE TABLE IF NOT EXISTS designs (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, created TEXT NOT NULL, updated TEXT NOT NULL, revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS design_revisions (
    design_id TEXT NOT NULL REFERENCES designs(id) ON DELETE CASCADE, revision INTEGER NOT NULL,
    saved TEXT NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL, PRIMARY KEY (design_id, revision));
CREATE TABLE IF NOT EXISTS inbox (
    request_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, response TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS enclosures (
    id INTEGER PRIMARY KEY, record_id TEXT NOT NULL, created TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sent (
    request_id TEXT PRIMARY KEY, source_uri TEXT NOT NULL, action TEXT NOT NULL, created TEXT NOT NULL,
    arguments TEXT NOT NULL, response TEXT);
CREATE INDEX IF NOT EXISTS sent_by_source ON sent(source_uri);
CREATE INDEX IF NOT EXISTS enclosures_by_record ON enclosures(record_id);
"""


def path():
    return service.data_dir() / "library.sqlite"


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def encoded(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value) -> str:
    return hashlib.sha256(encoded(value).encode("utf-8")).hexdigest()


_shared = ContextVar("shannon_shared_connection", default=None)


@contextmanager
def sandbox():
    """One transaction that every read and write of this module joins; an exception undoes all of it."""
    with writer() as db:
        token = _shared.set(db)
        try:
            yield db
        finally:
            _shared.reset(token)


@contextmanager
def writer():
    if _shared.get() is not None:
        yield _shared.get()
        return
    path().parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path(), timeout=15, isolation_level=None, check_same_thread=False)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
        except BaseException:
            db.execute("ROLLBACK")
            raise
        db.execute("COMMIT")


def rows(query: str, arguments=()) -> list[sqlite3.Row]:
    if _shared.get() is not None:
        return _shared.get().execute(query, arguments).fetchall()
    if not path().is_file():
        return []
    with closing(sqlite3.connect(path(), timeout=15)) as db:
        db.row_factory = sqlite3.Row
        return db.execute(query, arguments).fetchall()


def design_uri(design_id: str) -> str:
    return f"hoard://shannon/design/{design_id}"


def _summary(row) -> dict:
    return {"id": row["id"], "uri": design_uri(row["id"]), "name": row["name"], "created": row["created"],
            "updated": row["updated"], "revision": str(row["revision"])}


def designs(query: str = "", limit: int = 100) -> list[dict]:
    words = [word.casefold() for word in query.split()]
    found = rows("""SELECT designs.*, json_array_length(design_revisions.body, '$.components') AS components
                    FROM designs JOIN design_revisions
                      ON design_revisions.design_id = designs.id AND design_revisions.revision = designs.revision
                    ORDER BY designs.updated DESC, designs.rowid DESC""")
    return [_summary(row) | {"components": row["components"]} for row in found
            if all(word in row["name"].casefold() for word in words)][:limit]


def design(design_id: str, revision: str | int | None = None) -> dict:
    if not re.fullmatch(r"[0-9A-Za-z_-]{1,80}", design_id or ""):
        raise KeyError(design_id)
    found = rows("SELECT * FROM designs WHERE id=?", (design_id,))
    if not found:
        raise KeyError(design_id)
    row = found[0]
    try:
        wanted = row["revision"] if revision in (None, "") else int(revision)
    except (TypeError, ValueError):
        raise KeyError(f"{design_id}@{revision}") from None
    body = rows("SELECT body, saved FROM design_revisions WHERE design_id=? AND revision=?", (design_id, wanted))
    if not body:
        raise KeyError(f"{design_id}@{revision}")
    history = rows("SELECT revision, saved FROM design_revisions WHERE design_id=? ORDER BY revision DESC", (design_id,))
    content = json.loads(body[0]["body"])
    return {**_summary(row), "revision": str(wanted), "latest": str(row["revision"]), "saved": body[0]["saved"],
            "design": content, "private": content.get("private") is True,
            "history": [{"revision": str(item["revision"]), "saved": item["saved"]} for item in history]}


def save(content: dict, design_id: str | None = None, name: str | None = None) -> dict:
    """Save a draft as it is, complete or not. The same content keeps its revision."""
    if not isinstance(content, dict) or not isinstance(content.get("components"), list) or not content["components"]:
        raise DesignError("the design has no components")
    title = (name or "").strip() or str(content.get("name") or "").strip() or "Unnamed design"
    content = {**content, "name": title}
    body, mark, stamp = encoded(content), digest(content), now()
    with writer() as db:
        if design_id:
            row = db.execute("SELECT revision FROM designs WHERE id=?", (design_id,)).fetchone()
            if row is None:
                raise KeyError(design_id)
            last = db.execute("SELECT digest FROM design_revisions WHERE design_id=? AND revision=?",
                              (design_id, row["revision"])).fetchone()
            revision = row["revision"]
            if last["digest"] != mark:
                revision += 1
                db.execute("UPDATE designs SET name=?, updated=?, revision=? WHERE id=?", (title, stamp, revision, design_id))
        else:
            design_id, revision, last = uuid.uuid4().hex, 1, None
            db.execute("INSERT INTO designs VALUES (?,?,?,?,?)", (design_id, title, stamp, stamp, revision))
        if last is None or last["digest"] != mark:
            db.execute("INSERT INTO design_revisions VALUES (?,?,?,?,?)", (design_id, revision, stamp, mark, body))
    return design(design_id)


def edit(design_id: str, components: list[dict] | None = None, remove: list[str] | None = None, nets: dict | None = None, changes: dict | None = None) -> dict:
    """Change parts by reference (only the fields given; ``None`` removes a field), nets by name and other sections of a saved design.
    Read and written with nobody writing in between, so several at once all stay."""
    with sandbox():
        return _edit(design_id, components, remove, nets, changes)


def _edit(design_id, components, remove, nets, changes) -> dict:
    content = json.loads(json.dumps(design(design_id)["design"]))
    parts = {str(part.get("ref")): part for part in content["components"]}
    gone = {str(ref) for ref in remove or []}
    for change in components or []:
        ref = str(change.get("ref") or "")
        if not ref:
            raise DesignError("component refs must be unique and non-empty (got '')")
        merged = {**parts.get(ref, {}), **change}
        parts[ref] = {key: value for key, value in merged.items() if value is not None}
    content["components"] = [part for ref, part in parts.items() if ref not in gone]
    wires = {**(content.get("nets") or {}), **(nets or {})}
    content["nets"] = {name: [pin for pin in pins if str(pin).rpartition(".")[0] not in gone] for name, pins in wires.items() if pins is not None}
    for section, value in (changes or {}).items():
        if section in ("components", "nets"):
            continue
        content[section] = {**content[section], **value} if isinstance(value, dict) and isinstance(content.get(section), dict) else value
    return save(content, design_id)


def delete(design_id: str) -> dict:
    with writer() as db:
        if not db.execute("DELETE FROM designs WHERE id=?", (design_id,)).rowcount:
            raise KeyError(design_id)
        db.execute("DELETE FROM sent WHERE source_uri=?", (design_uri(design_id),))
    return {"status": "deleted", "uri": design_uri(design_id)}


def forget_record(record_id: str) -> None:
    if not path().is_file():
        return
    with writer() as db:
        db.execute("DELETE FROM enclosures WHERE record_id=?", (record_id,))
        db.execute("DELETE FROM sent WHERE source_uri=?", (service.record_uri(record_id),))


def enclosures(record_id: str) -> list[dict]:
    return [{"id": row["id"], "attached": row["created"], **json.loads(row["body"])}
            for row in rows("SELECT * FROM enclosures WHERE record_id=? ORDER BY id DESC", (record_id,))]


def deliveries(source_uri: str) -> list[dict]:
    return [{"action": row["action"], "sent": row["created"], "request_id": row["request_id"],
             "payload": {key: value for key, value in json.loads(row["arguments"])["payload"].items() if key in ("quantity", "requested_by")},
             "response": json.loads(row["response"]) if row["response"] else {"status": "pending", "request_id": row["request_id"]}}
            for row in rows("SELECT * FROM sent WHERE source_uri=? ORDER BY rowid DESC", (source_uri,))]


def component_uses(part_key: str) -> list[dict]:
    """Saved designs whose current revision needs this part, with the references that use it."""
    from . import bom

    uses = []
    for item in designs(limit=1000):
        saved = design(item["id"])
        try:
            listing = bom.component_list(saved["design"])
        except DesignError:
            continue
        for group in listing["groups"]:
            if group["part_key"] == part_key:
                uses.append({**item, "refs": group["refs"], "quantity": group["quantity"], "part": group})
    return uses
