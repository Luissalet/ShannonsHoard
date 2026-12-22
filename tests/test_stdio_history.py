"""What an agent does over stdio with the app closed is in the history of the app, as its own and of its conversation."""
import asyncio
import json

from shannon import examples, mcp_server
from shannon.hoard_link.bridge import CatalogBridge
from shannon.hoard_link.net import free_port


def test_a_write_over_stdio_is_in_the_history(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setenv("SHANNON_DATA", str(data))
    monkeypatch.setenv("HOARD_AGENT_ID", "helper")
    monkeypatch.setenv("HOARD_AGENT_SESSION", "talk-1")
    bridge = CatalogBridge(app="shannon", service="shannon-hoard", package="shannon", default_port=free_port(), token_file=data / "mcp-token", local=mcp_server.application)
    assert not data.exists()
    done = asyncio.run(bridge.call("shannon_save_design", {"design": examples.get(), "design_id": None, "name": "Prueba"}))
    assert not done.is_error, done.body
    rows = [json.loads(line) for line in (data / "agent_journal.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(r["agent"], r["session"]) for r in rows] == [("helper", "talk-1")]
