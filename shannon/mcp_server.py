"""MCP tools. Discovery is static: listing tools computes and writes nothing."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from . import asks, bom, compare, handoffs, library, service
from .design import DesignError

mcp = MCPServer("Shannon's Hoard")
READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


def _guarded(fn):
    """Missing saved items and unreadable designs as answers an agent can act on."""
    try:
        return fn()
    except KeyError as error:
        return {"status": "invalid", "error": f"not found: {error.args[0] if error.args else error}"}
    except DesignError as error:
        return {"status": "needs-input" if error.questions else "invalid", "error": str(error), "questions": error.questions}


@mcp.tool(annotations=READ)
def shannon_health() -> dict:
    """Report that the bench answers, with its version. Opens no design and computes nothing."""
    return {"ok": True, "service": "shannon-hoard", "version": service.VERSION}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_examples(example_id: str | None = None) -> dict | list:
    """List the worked designs (a machine temperature node and three broken variants) or return one. The list includes a family URI for each example."""
    return service.example(example_id) if example_id else service.example_list()


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_parts() -> dict:
    """Boards with every pin's capabilities (ADC, input-only, strapping), voltage limits and ADC data; regulators."""
    return service.parts()


@mcp.tool()
def shannon_check(design: dict) -> dict:
    """Check a design: connectivity (unknown pins, shorts, unconnected pins, floating nets), electrical limits across the
    sensor range (pin over-voltage relative to the board ground, rail conflicts, regulator dropout/overload/heat,
    LED and pin currents, power budget propagated through cascaded regulators independently of component order)
    and firmware coherence (pins read or driven by the code versus the wiring, ADC pins, input-only pins, ADC2 with Wi-Fi).
    A missing MCU ground is a wiring error. Missing values come back as questions. Saved as a record."""
    return service.check(design)


@mcp.tool()
def shannon_sensor_study(design: dict, samples: int = 2000) -> dict:
    """Sensor chain from the physical variable to ADC code: nominal transfer, resolution, Monte Carlo and worst-case error
    with every tolerance, range that meets the accuracy target, firmware lookup table and acceptance bands for a physical test."""
    return service.sensor(design, samples)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_firmware_header(design: dict | None = None, address: str | None = None) -> dict:
    """C header with the ADC-code-to-value table that matches the circuit, and its round-trip error. Give a design or the
    family address of a saved one."""
    return _guarded(lambda: service.firmware_header(design or compare.resolve({"uri": address})[0]))


@mcp.tool()
def shannon_evaluate_measurements(design: dict, readings: list[dict], noise_lsb: int = 4) -> dict:
    """Compare readings taken on the real board ({value, codes:[...]}) with the acceptance bands: pass, fail, unstable or
    rail (open or shorted sensor). Does not recalibrate anything."""
    return service.measurements(design, readings, noise_lsb)


@mcp.tool(annotations=READ)
def shannon_measurement_template(design: dict, noise_lsb: int = 4) -> dict:
    """CSV with the design's test points, expected codes and acceptance bands, with empty columns for the readings."""
    return service.measurement_template(design, noise_lsb)


@mcp.tool()
def shannon_evaluate_measurements_csv(design: dict, csv_text: str, noise_lsb: int = 4) -> dict:
    """Evaluate the filled measurement template, or any CSV with a value column and reading columns. Saved as a record."""
    return service.measurements_csv(design, csv_text, noise_lsb)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_enclosure(design: dict, wall: float = 2.0, clearance: float = 1.5, cable_hole: float = 6.0) -> dict:
    """Enclosure and lid as CAD specs (mm) for Vulcan's Hoard, sized from design.board (width_mm, depth_mm, height_mm)."""
    return service.enclosure(design, wall, clearance, cable_hole)


@mcp.tool()
def shannon_import_kicad(netlist_path: str | None = None, netlist: str | None = None, supplies: list[dict] | None = None) -> dict:
    """Read a KiCad netlist export (.net) from a path or text into a design; supplies = [{net, voltage, tolerance, max_ma}].
    KiCad is not launched. What cannot be inferred is returned as questions."""
    if bool(netlist_path) == bool(netlist):
        return {"status": "invalid", "error": "give netlist_path or netlist", "questions": []}
    if netlist_path:
        import pathlib
        p = pathlib.Path(netlist_path)
        if p.suffix.lower() != ".net" or not p.is_file():
            return {"status": "invalid", "error": f"{netlist_path} is not an existing .net file", "questions": []}
        with p.open(encoding="utf-8", errors="replace") as source:
            text = source.read(service.MAX_NETLIST_CHARS + 1)
        return service.import_kicad(text, p.stem, supplies)
    return service.import_kicad(netlist, "KiCad netlist", supplies)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_records(record_id: str | None = None, limit: int = 50) -> dict | list:
    """List saved checks and studies, or read one with the exact design it used. Includes family URIs."""
    if record_id:
        try:
            return service.record(record_id)
        except KeyError:
            return {"status": "invalid", "error": f"unknown record {record_id}"}
    return service.records(limit)


@mcp.tool()
def shannon_delete_record(record_id: str) -> dict:
    """Delete a saved check or study and the enclosures attached to it."""
    return _guarded(lambda: service.delete_record(record_id))


@mcp.tool(annotations=READ)
def shannon_designs(design_id: str | None = None, revision: str | None = None, query: str = "", limit: int = 50) -> dict | list:
    """List the design library by name, or read one design at its latest or an earlier revision, with its history."""
    return _guarded(lambda: library.design(design_id, revision)) if design_id else library.designs(query, limit)


@mcp.tool()
def shannon_save_design(design: dict, design_id: str | None = None, name: str | None = None) -> dict:
    """Save a design in the library without computing anything, complete or not. With design_id, adds a revision to it;
    the same content keeps its revision. Returns the family address and revision."""
    return _guarded(lambda: library.save(design, design_id, name))


@mcp.tool()
def shannon_edit_design(design_id: str, components: list[dict] | None = None, remove: list[str] | None = None, nets: dict | None = None, changes: dict | None = None) -> dict:
    """Change a saved design and keep the earlier revision. components = [{ref, …only the fields that change}] (a new ref adds the part, null removes a field); remove = refs to take out; nets = {name: ["REF.PIN", …] or null}; changes = other sections (name, sensor, board, firmware). In a proposal each value is a change the person keeps or discards."""
    return library.edit(design_id, components, remove, nets, changes)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_case_fits(path: str, name: str = "", clearance: float = 1.0) -> dict:
    """Say which saved boards fit inside a case (¿cabe mi placa?): measures the room of an STL in mm and compares it with the board size of every saved design."""
    return asks.case_fits(path, name, clearance)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_firmware_fits(source: str, name: str = "") -> dict:
    """Say whether an Arduino-style sketch matches the wiring of a saved design (¿encaja este firmware con mi placa?), and what does not."""
    return asks.firmware_fits(source, name)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
def shannon_part_needed(name: str, about: str | None = None) -> dict:
    """Say which saved designs need a part, by the way a person names it: "resistencia 10k 1 %", "ESP32 DevKit" (¿en qué circuito se usa?). about: the family address of the thing asked about."""
    return asks.part_uses(name)


@mcp.tool()
def shannon_delete_design(design_id: str) -> dict:
    """Delete a design and all its revisions from the library."""
    return _guarded(lambda: library.delete(design_id))


@mcp.tool(annotations=READ)
def shannon_components(design: dict | None = None, address: str | None = None, revision: str | None = None) -> dict:
    """Component list of a design, or of the saved design, record or example at a family address: one line per reference
    with value, unit, tolerance, quantity, connected pins and part address, plus equivalent parts grouped with their
    total. Incomplete designs are listed and the missing values named."""
    def go():
        content, ref = (design, None) if design else compare.resolve({"uri": address, "revision": revision})
        listing = bom.component_list(content)
        return {"status": "ok", "design": ref, **listing, "columns": bom.table_columns(), "csv": bom.table_csv(listing, ref).decode()}
    return _guarded(go)


@mcp.tool(annotations=READ)
def shannon_component_uses(part_key: str) -> dict:
    """Which saved designs use a part (the last piece of its hoard://shannon/component/ address), with the references."""
    return {"uri": bom.part_uri(part_key), "uses": library.component_uses(part_key)}


@mcp.tool(annotations=READ)
def shannon_compare_designs(before: dict | str, after: dict | str) -> dict:
    """Compare two designs, given inline or by family address: parts added, removed and changed, pins moved between nets,
    sensor, board and firmware changes, and the verdict of each one with the findings that appear or go away."""
    return _guarded(lambda: compare.compare_references(before, after))


@mcp.tool(annotations=READ)
def shannon_design_choices(query: str = "", limit: int = 30) -> dict:
    """Find saved designs and checks by name, as references (address and revision) that another app can attach to."""
    return handoffs.design_choices(query, limit)


@mcp.tool()
def attach_enclosure(v: int, request_id: str, flow_id: str, origin: handoffs.Ref, scope: dict, project: handoffs.Ref,
                     payload: handoffs.EnclosurePayload) -> dict:
    """Attach a case model and its optional thermal study to a sensor's design record. Checks that the board fits and that
    the study used that same model revision when their apps answer. Returns a replayable family receipt."""
    return handoffs.attach_enclosure(handoffs.EnclosureDelivery(
        v=v, request_id=request_id, flow_id=flow_id, origin=origin, scope=scope, project=project, payload=payload))


@mcp.tool(annotations=READ)
def family_delivery_get(request_id: str) -> dict:
    """Read the receipt of a family delivery received by Shannon."""
    return handoffs.receipt(request_id)


@mcp.tool(annotations=READ)
def shannon_enclosures(record_id: str) -> dict:
    """Case models and thermal studies attached to a record, with the fit and the temperatures reported by their apps."""
    return {"record": service.record_uri(record_id), "enclosures": library.enclosures(record_id)}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
def shannon_project_choices(query: str = "") -> dict:
    """Find active projects by name, as the reference and scope that the sending tools take."""
    return handoffs.project_choices(query)


@mcp.tool()
def shannon_send_parts(source_kind: str, source_id: str, quantity: int, requested_by: str, refs: list[str] | None = None,
                       project: handoffs.Ref | None = None, scope: dict | None = None, revision: str | None = None,
                       include_supplies: bool = False) -> dict:
    """Prepare a workshop lot with the parts of a saved design ('design') or check ('record'): one line per reference, for
    quantity units by requested_by (YYYY-MM-DD). Without a project, one named after the design is created."""
    return _guarded(lambda: handoffs.send_parts(source_kind, source_id, handoffs.LotRequest(
        quantity=quantity, requested_by=requested_by, refs=refs, project=project, scope=scope, revision=revision,
        include_supplies=include_supplies)))


@mcp.tool()
def shannon_send_table(source_kind: str, source_id: str, project: handoffs.Ref | None = None, scope: dict | None = None,
                       revision: str | None = None) -> dict:
    """Save the component list of a saved design or check as a CSV in a project, registered with the design revision."""
    return _guarded(lambda: handoffs.send_table(source_kind, source_id, handoffs.Destination(
        project=project, scope=scope, revision=revision)))


@mcp.tool()
def shannon_build_enclosure(source_kind: str, source_id: str, wall: float = 2.0, clearance: float = 1.5,
                            cable_hole: float = 6.0, revision: str | None = None) -> dict:
    """Make the case and lid of a saved design in the 3D studio and attach the case to the design's record. mm."""
    return _guarded(lambda: handoffs.build_enclosure(source_kind, source_id, handoffs.EnclosureBuild(
        wall=wall, clearance=clearance, cable_hole=cable_hole, revision=revision)))


@mcp.tool(annotations=READ)
def shannon_deliveries(address: str) -> list[dict]:
    """What was sent from the saved design or record at this address, with each receipt."""
    return library.deliveries(address.partition("#")[0])


@mcp.tool()
def shannon_publish(source_kind: str, source_id: str) -> dict:
    """Publish a saved design or check in central memory: address, name, component summary and findings."""
    return _guarded(lambda: handoffs.publish(source_kind, source_id))


try:  # the skills this app carries, for the agent that connects
    from shannon.hoard_link import skills as _family_skills
    _family_skills.attach(mcp, 'shannon', root=__file__)
except Exception:  # noqa: BLE001 - the bridge works without them
    pass


def application():
    """The app's own route by itself, for the calls that arrive while it is closed. Making it writes nothing."""
    from fastapi import FastAPI

    from shannon.agent_bridge import router
    app = FastAPI()
    app.include_router(router)
    return app


def main() -> None:
    """Serve over stdio through the app's own route: in the running app when it is open, here when it is closed. Either way what
    an agent does is in the history of the app, can be undone, and an agent that only proposes leaves a proposal."""
    from shannon.hoard_link.bridge import CatalogBridge
    CatalogBridge(app="shannon", service="shannon-hoard", package="shannon", default_port=5245, title="Shannon's Hoard", root=__file__,
                  token_file=service.data_dir() / "mcp-token", default_timeout=3600, local=application).run_bridge()


if __name__ == "__main__":
    main()
