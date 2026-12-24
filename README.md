# Shannon's Hoard

Local small-electronics checker: a circuit, the microcontroller that reads it, its firmware and its enclosure, checked together. [Español](README.es.md)

![Shannon's Hoard](app-icon.png)

## What it is

Shannon catches the wiring, limit and firmware mistakes that cost a board respin, says how accurate a sensor chain really is once every tolerance is counted, writes the firmware conversion table that matches the circuit, gives acceptance bands for the first physical test, and sizes an enclosure for Vulcan's Hoard.

It is not a schematic editor and does not launch KiCad: it reads KiCad's netlist export, or a design written as JSON.

## What it does

- **Edit from the wiring map**: in the Components tab, pick a part to change its value, its tolerance and the net of each pin, or add and remove parts; the editor follows. Check lists the findings, takes you to the part on the map and keeps the check as a record.
- **Questions from other apps**: `shannon_case_fits` measures the room in a case (STL) and says which saved boards fit and with how much to spare; `shannon_firmware_fits` says whether a sketch uses the pins that are wired; `shannon_part_needed` says which designs need a part by its name ("resistor 10k 1%").
- **Proposed changes**: an agent changes a design with `shannon_edit_design`; in a proposal, each value, pin or part is kept or discarded on its own under the design it touches, or in the Hub, and each change leaves its revision.
- **Things of the family**: Space looks at designs and checks (the map, drawn), they can be taken to other apps, and they export as CSV, SVG, JSON or a Markdown report.

- **Design object** (JSON): components (resistor, capacitor, NTC thermistor, LED, connector, supply, regulator, microcontroller board, generic), nets as `REF.PIN` lists, the sensor chain (element, variable, range, accuracy target, ADC pin), firmware source and board size. Values accept `10k`, `4k7`, `100n`. Missing values (a thermistor without beta, a resistor without value, a supply without voltage) come back as questions.
- **Boards with real pin capabilities**: ESP32 DevKit v1 (ADC1/ADC2, input-only GPIO34, GPIO35, GPIO36 and GPIO39, strapping pins, 3.6 V limit), Arduino Uno (A0-A5, 5 V logic) and Raspberry Pi Pico (GP26-28 ADC). The built-in regulator presets are AMS1117-3.3, MCP1700-3.3 and LM7805. Custom regulators can specify their output voltage, dropout and current limit.
- **Connectivity checks**: unknown references or pins, pins on two nets (shorts), single-pin nets, floating passive nets and missing circuit ground. The checks flag unconnected pins on resistors, capacitors, NTC thermistors, LEDs, regulators and power supplies, and check each microcontroller board's ground separately.
- **Electrical checks** by DC nodal analysis: signal pin voltages relative to each board's ground at 15 points across the sensor range, or at 25 °C without a sensor range. The nominal operating point is at 25 °C. Checks cover supply voltage mismatches, rails driven twice, regulator dropout, overload and dissipation, LED current and input-only drivers. The power budget follows loads through cascaded regulators and reports supply cycles.
- **Firmware coherence** (Arduino-style C/C++ for a single board): pins resolved through `#define`, `const` and `constexpr`, ADC use and wiring, outputs on input-only pins, ADC2 conflicts with Wi-Fi, unwired or unused pins, and the ADC resolution declared in code. The sensor model uses the board resolution or the design's `sensor.adc_bits` override.
- **Sensor study**: transfer from the physical variable to ADC code, resolution per LSB, Monte Carlo over the modelled tolerances (resistors, NTC R25 and beta, supply and regulator voltages), saturation and monotonicity. When the board's ratiometric reference rail is connected and `sensor.adc_ref` is unset, each simulation uses that rail's calculated voltage as the ADC reference. In other cases the reference has its own tolerance. The worst-case analysis tests all combinations of extremes for up to 12 inputs, counting the ADC reference even in ratiometric mode. Above that limit, the accuracy estimate uses the maximum Monte Carlo error. The comparison with the accuracy target adds half an LSB in the physical unit.
- **Firmware table**: a C99 header (`sensor_table.h`) with the code-to-value table of the nominal circuit and its interpolation function, with the round-trip error.
- **Physical test**: acceptance bands at the design's reference points, or at the range minimum, midpoint and maximum by default. Per-point verdicts are pass, fail, unstable, rail (which can indicate an open or shorted sensor), or unknown point. The overall verdict also checks monotonicity.
- **Enclosure**: an open box with floor and cable hole, plus a matching lid, as CAD specs (mm) for Vulcan's Hoard. Dimensions come from the width, depth and tallest component height entered in the design.
- **Design library**: save a draft by name without running anything, complete or not. Each saved change is a revision that can be opened again. The editor keeps the draft while you look at records and other designs.
- **Component list and wiring map**: one line per reference with value, unit, tolerance, quantity and pins, and equal parts grouped with their total. The map draws each component over the nets it touches. Pick a part or a net to see what it connects to, also from a finding of the check. A partial netlist can be listed, with its missing values marked. CSV download.
- **Design comparison**: the editor against a saved design, a record or an example. Shows parts added, removed and changed, pins moved between nets, sensor, board and firmware changes, and the findings that appear or go away.
- **Measurements in CSV**: a template with the test points and their bands, and the filled file (commas, semicolons or tabs) read by the same evaluator as readings typed by hand.
- **KiCad netlist import** (.net, S-expression exports from KiCad 6–8): components by library symbol, resistor and capacitor values and tolerances from the value field, thermistor beta from `10k B3950`, ESP32/Uno/Pico pins from pin functions (`IO34` → `GPIO34`) and regulators by part. Supply details are provided explicitly. The imported design contains components and nets, with questions for details the importer could not infer.
- **Drop a netlist**: a `.net` file dropped anywhere on the workbench is imported with the supply written in the import card.
- **Attached enclosures**: a 3D model and its thermal study stay linked to the record of the design they were made for. Shannon checks that the board fits in the model and that the study used that same geometry revision, and shows its temperatures.
- **Records** of completed checks, sensor studies and measurement evaluations with the exact input design. Measurement records also keep the readings.

Worked example included: a machine temperature node (ESP32, 10k NTC divider on GPIO34, AMS1117 from USB 5 V, status LED) that checks clean. With the example's tolerances, the model meets ±2.5 °C from 10 to 84 °C within the full −20 to 120 °C range. Reference points are an ice bath, room temperature with a reference thermometer, and boiling water. The checks catch three broken variants (wrong firmware pin, divider fed from 5 V, LED on an input-only pin).

## Run

Requires Python 3.11 or later. For the tests, install `".[test]"` and run `python -m pytest`.

Windows:

```powershell
git clone https://github.com/Luissalet/ShannonsHoard.git
cd ShannonsHoard
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m shannon   # http://127.0.0.1:5245
```

Linux and macOS:

```sh
git clone https://github.com/Luissalet/ShannonsHoard.git
cd ShannonsHoard
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m shannon   # http://127.0.0.1:5245
```

The web workbench is in English and Spanish, following the browser. Choose an example or an empty design, edit the JSON design or import a `.net` file, and run a check or sensor study; once a design has been checked, the count of errors and warnings follows each change. The Firmware tab holds the code of the design, the pins it uses and `sensor_table.h`, and a firmware finding leads to its line. The Enclosure tab holds the size of the board, the drawing of the box and `enclosure.cad.json` and `lid.cad.json`. The Sensor tab takes test readings, and the Records tab opens saved reports.

Use `python -m shannon --port PORT` to change the loopback port. Set `SHANNON_DATA` to give HTTP and MCP the same custom data directory. The default is `data/` beside the package, with reports under `records/`.

## HTTP API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | web workbench |
| GET | `/api/health` | service identifier `shannon-hoard` and version |
| GET | `/api/parts` | boards with pin capabilities, regulators |
| GET | `/api/examples`, `/api/examples/{id}` | worked design and broken variants (`machine_sensor:wrong_pin`, …) |
| POST | `/api/check` | `{design}` → issues, operating point, power budget, firmware pin use |
| POST | `/api/sensor` | `{design, samples, seed}` → transfer, errors, accuracy range, firmware table, test plan. Defaults to 2,000 samples and seed 7, with 100–20,000 samples allowed. |
| POST | `/api/firmware/header` | `{design}` → `sensor_table.h` |
| POST | `/api/measurements` | `{design, readings: [{value, codes}], noise_lsb}` → verdicts and test plan. A reading can also use a single `code`. The default noise allowance is 4 LSB. |
| POST | `/api/enclosure` | `{design, wall, clearance, cable_hole}` → Vulcan CAD specs. Optional dimensions default to 2, 1.5 and 6 mm, respectively. |
| POST | `/api/import/kicad` | `{netlist, name, supplies: [{net, voltage, tolerance, max_ma}]}` → design, status and questions. `name` and `supplies` are optional. |
| POST | `/api/measurements/template.csv`, `/api/measurements/csv` | template with the test points; `{design, csv_text}` → verdicts of the filled template |
| GET, POST | `/api/designs` | find by name (`q`); save `{design, name, design_id}`. With `design_id` it adds a revision. |
| GET, DELETE | `/api/designs/{id}` | a design at its latest or `?revision=`, with its history |
| POST | `/api/components`, `/api/components.csv` | `{design}` → lines, groups and nets |
| GET | `/api/components/{part}` | saved designs that use the part, with the references |
| POST | `/api/compare` | `{before, after}`, each one a design or a family address |
| POST | `/api/designs/{id}/send/parts`, `/send/table`, `/build-enclosure`, `/publish` | send a lot to the workshop, save the table in a project, make the case in 3D and publish in central memory. Also under `/api/records/{id}/…`. |
| GET | `/api/designs/{id}/deliveries` | what was sent from a design, with its receipts |
| GET | `/api/records?limit=100`, `/api/records/{id}` | saved checks, studies and measurement evaluations. `DELETE` removes one and `/enclosures` lists its cases. |

For checks, studies, header generation, measurement evaluation and enclosure generation, invalid or incomplete designs return HTTP 422 with details. KiCad import returns its status and questions in the response body.

## Limits

DC only: no transients, filtering, noise, self-heating of the thermistor or ADC sampling effects. The power budget accounts for LEDs and MCU outputs outside the nodal solver. The ESP32 ADC is modelled as ideal and linear. The real one needs calibration. The library describes three boards and provides three regulator presets. Firmware checks are pattern-based for Arduino-style code. A simulation does not prove how a real board behaves or certify compliance. The test bands help compare real readings with the model.

## Connection with Faustus and Hoard Hub

`faustus-plugin.json` registers the app as a Faustus plugin. The Hub starts the web application explicitly, on a port that adapts if the default is taken. The panel passes the current circuit draft (including incomplete JSON) and the most recent JSON POST's exact input and result summary. The firmware header download uses a text response. The conversation, model and tools stay in Faustus.

The manifest's `x-knowledge` block tells the family's central memory what this app knows: it the kinds it writes (`design`, `record`); it emits no event. See the Hub's docs/KNOWLEDGE.md.

The panel uses `GET /api/copilot/info`, `GET /api/copilot/panel.js`, `GET /api/copilot/launcher.js` and `POST /api/copilot/proxy`. The Faustus URL can be set with `SHANNON_FAUSTUS_URL` or the shared `HOARD_FAUSTUS_URL`. The panel relay accepts `HOARD_FAUSTUS_TOKEN` for Faustus authentication.

**Open by address.** Designs, records and worked examples have family addresses. Opening one loads its design in the editor unless you have an unsaved draft there. Each kind of part also has an address (`hoard://shannon/component/resistor-10k-1pct`), the same in every design, so that the inventory recognises its stock. With the locator `design:<id>:<reference>` it opens the design and marks the component in the map. Eligible public records can show related items from central memory using their saved names.

**Deliveries.** `plan_from_parts` takes one line per reference to the workshop, with the quantity and date of the lot. `register_design_table` saves the list in an Atlas project with the design revision. `attach_enclosure` receives the case and the thermal study. If the destination is stopped, the page offers to start it and send. A retry recovers the earlier delivery instead of repeating it.

MCP (stdio, `python -m shannon.mcp_server`) starts no HTTP application. A call goes to the app when it is open and is answered in place when it is closed; either way it is in the history of the app, can be undone, and an agent that only proposes leaves a proposal.

| Group | Tools |
| --- | --- |
| Pure reads (read-only hint, usable in Faustus Plan mode, with no records or files created) | `shannon_examples`, `shannon_parts`, `shannon_firmware_header`, `shannon_enclosure` |
| Checks, studies and measurement evaluations (save records) | `shannon_check`, `shannon_sensor_study`, `shannon_evaluate_measurements` |
| KiCad import from a `.net` path or netlist text | `shannon_import_kicad` |
| Records | `shannon_records`, `shannon_delete_record`, `shannon_enclosures` |
| Designs and components | `shannon_designs`, `shannon_save_design`, `shannon_edit_design`, `shannon_delete_design`, `shannon_components`, `shannon_component_uses`, `shannon_compare_designs` |
| Questions | `shannon_case_fits`, `shannon_firmware_fits`, `shannon_part_needed` |
| Measurements in CSV | `shannon_measurement_template`, `shannon_evaluate_measurements_csv` |
| Family | `attach_enclosure`, `family_delivery_get`, `shannon_design_choices`, `shannon_project_choices`, `shannon_send_parts`, `shannon_send_table`, `shannon_build_enclosure`, `shannon_deliveries`, `shannon_publish`, `shannon_health` |

The running app serves the same tools at `/api/agent/tools` and `/api/agent/call` for the Hub.

The plugin declares `electronics-wiring-check`, `spec-driven-development` and `verification-loop` in its skills block. Choose skills in the Hub's Skills tab. When the app has local skill copies, MCP names them on connection and offers them as `skill-<slug>` prompts. Use `skills_list` and `skill_read` to list and read them, and `skills_library` and `skills_assign` to search and assign them. `SHANNON_DATA_DIR` can point the MCP skills bridge to a different directory for these copies. `HOARD_SKILLS=0` disables the bridge.

## Project layout

| Path | Contents |
| --- | --- |
| `shannon/circuit.py`, `shannon/analysis.py` | Netlist model and DC nodal analysis |
| `shannon/design.py`, `shannon/parts.py` | Design object and board/regulator library |
| `shannon/firmware.py` | Firmware pin analysis and header generation |
| `shannon/kicad.py` | KiCad netlist import |
| `shannon/service.py`, `shannon/app.py`, `shannon/static/` | Service, HTTP API and web page |
| `shannon/library.py`, `shannon/bom.py`, `shannon/compare.py` | Design library, component list and comparison |
| `shannon/asks.py`, `shannon/phrases.py` | Questions from other apps; the findings in Spanish |
| `shannon/family_materials.py`, `shannon/design_proposals.py` | Things and materials for the family; changes proposed to a design |
| `shannon/handoffs.py` | Deliveries with the other apps |
| `shannon/mcp_server.py`, `shannon/agent_bridge.py` | MCP server and its HTTP route for the Hub |
| `shannon/hoard_link/` | Shared Hoard family code |
| `tests/` | Test suite. Two tests compile generated C99 headers with `gcc` or `cc` and skip when neither command is available. |
| `docs/` | Research notes (Spanish) |

## Credits

Python with NumPy; the generated header is plain C99.
