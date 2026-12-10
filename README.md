# Shannon's Hoard

Local small-electronics checker: a circuit, the microcontroller that reads it, its firmware and its enclosure, checked together. [Español](README.es.md)

![Shannon's Hoard](app-icon.png)

## What it is

Shannon catches the wiring, limit and firmware mistakes that cost a board respin, says how accurate a sensor chain really is once every tolerance is counted, writes the firmware conversion table that matches the circuit, gives acceptance bands for the first physical test, and sizes an enclosure for Vulcan's Hoard.

It is not a schematic editor and does not launch KiCad: it reads KiCad's netlist export, or a design written as JSON.

## What it does

- **Design object** (JSON): components (resistor, capacitor, NTC thermistor, LED, connector, supply, regulator, microcontroller board, generic), nets as `REF.PIN` lists, the sensor chain (element, variable, range, accuracy target, ADC pin), firmware source and board size. Values accept `10k`, `4k7`, `100n`. Missing values (a thermistor without beta, a resistor without value, a supply without voltage) come back as questions.
- **Boards with real pin capabilities**: ESP32 DevKit v1 (ADC1/ADC2, input-only GPIO34, GPIO35, GPIO36 and GPIO39, strapping pins, 3.6 V limit), Arduino Uno (A0-A5, 5 V logic) and Raspberry Pi Pico (GP26-28 ADC). The built-in regulator presets are AMS1117-3.3, MCP1700-3.3 and LM7805. Custom regulators can specify their output voltage, dropout and current limit.
- **Connectivity checks**: unknown references or pins, pins on two nets (shorts), single-pin nets, floating passive nets and missing circuit ground. The checks flag unconnected pins on resistors, capacitors, NTC thermistors, LEDs, regulators and power supplies, and check each microcontroller board's ground separately.
- **Electrical checks** by DC nodal analysis: signal pin voltages relative to each board's ground at 15 points across the sensor range, or at 25 °C without a sensor range. The nominal operating point is at 25 °C. Checks cover supply voltage mismatches, rails driven twice, regulator dropout, overload and dissipation, LED current and input-only drivers. The power budget follows loads through cascaded regulators and reports supply cycles.
- **Firmware coherence** (Arduino-style C/C++ for a single board): pins resolved through `#define`, `const` and `constexpr`, ADC use and wiring, outputs on input-only pins, ADC2 conflicts with Wi-Fi, unwired or unused pins, and the ADC resolution declared in code. The sensor model uses the board resolution or the design's `sensor.adc_bits` override.
- **Sensor study**: transfer from the physical variable to ADC code, resolution per LSB, Monte Carlo over the modelled tolerances (resistors, NTC R25 and beta, supply and regulator voltages), saturation and monotonicity. When the board's ratiometric reference rail is connected and `sensor.adc_ref` is unset, each simulation uses that rail's calculated voltage as the ADC reference. In other cases the reference has its own tolerance. The worst-case analysis tests all combinations of extremes for up to 12 inputs, counting the ADC reference even in ratiometric mode. Above that limit, the accuracy estimate uses the maximum Monte Carlo error. The comparison with the accuracy target adds half an LSB in the physical unit.
- **Firmware table**: a C99 header (`sensor_table.h`) with the code-to-value table of the nominal circuit and its interpolation function, with the round-trip error.
- **Physical test**: acceptance bands at the design's reference points, or at the range minimum, midpoint and maximum by default. Per-point verdicts are pass, fail, unstable, rail (which can indicate an open or shorted sensor), or unknown point. The overall verdict also checks monotonicity.
- **Enclosure**: an open box with floor and cable hole, plus a matching lid, as CAD specs (mm) for Vulcan's Hoard. Dimensions come from the width, depth and tallest component height entered in the design.
- **KiCad netlist import** (.net, S-expression exports from KiCad 6–8): components by library symbol, resistor and capacitor values and tolerances from the value field, thermistor beta from `10k B3950`, ESP32/Uno/Pico pins from pin functions (`IO34` → `GPIO34`) and regulators by part. Supply details are provided explicitly. The imported design contains components and nets, with questions for details the importer could not infer.
- **Records** of completed checks, sensor studies and measurement evaluations with the exact input design. Measurement records also keep the readings.

Worked example included: a machine temperature node (ESP32, 10k NTC divider on GPIO34, AMS1117 from USB 5 V, status LED) that checks clean. With the example's tolerances, the model meets ±2.5 °C from 10 to 84 °C within the full −20 to 120 °C range. Reference points are an ice bath, room temperature with a reference thermometer, and boiling water. The checks catch three broken variants (wrong firmware pin, divider fed from 5 V, LED on an input-only pin).

## Run

Requires Python 3.11 or later. The `test` extra installs the test dependencies.

```
python -m venv .venv
.venv\Scripts\pip install -e .[test]
.venv\Scripts\python -m shannon            # http://127.0.0.1:5245
.venv\Scripts\python -m pytest
```

The web workbench is in English. Choose an example, edit the JSON design or import a `.net` file, then run a check or sensor study. Use the Sensor tab to enter test readings, the Firmware and Enclosure tabs to download `sensor_table.h`, `enclosure.cad.json` and `lid.cad.json`, and the Records tab to open saved reports.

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
| GET | `/api/records?limit=100`, `/api/records/{id}` | saved checks, studies and measurement evaluations |

For checks, studies, header generation, measurement evaluation and enclosure generation, invalid or incomplete designs return HTTP 422 with details. KiCad import returns its status and questions in the response body.

## Limits

DC only: no transients, filtering, noise, self-heating of the thermistor or ADC sampling effects. The power budget accounts for LEDs and MCU outputs outside the nodal solver. The ESP32 ADC is modelled as ideal and linear. The real one needs calibration. The library describes three boards and provides three regulator presets. Firmware checks are pattern-based for Arduino-style code. A simulation does not prove how a real board behaves or certify compliance. The test bands help compare real readings with the model.

## Connection with Faustus and Hoard Hub

`faustus-plugin.json` registers the app as a Faustus plugin. The Hub starts the web application explicitly, on a port that adapts if the default is taken. The panel passes the current circuit draft (including incomplete JSON) and the most recent JSON POST's exact input and result summary. The firmware header download uses a text response. The conversation, model and tools stay in Faustus.

The manifest's `x-knowledge` block tells the family's central memory what this app knows: it writes no kind; it emits no event. See the Hub's docs/KNOWLEDGE.md.

The panel uses `GET /api/copilot/info`, `GET /api/copilot/panel.js`, `GET /api/copilot/launcher.js` and `POST /api/copilot/proxy`. The Faustus URL can be set with `SHANNON_FAUSTUS_URL` or the shared `HOARD_FAUSTUS_URL`. The panel relay accepts `HOARD_FAUSTUS_TOKEN` for Faustus authentication.

**Open by address.** Saved records and worked examples have family addresses. Opening one loads its design in the editor and focuses the corresponding record or example. Eligible public records can show related items from central memory using their saved names.

MCP (stdio, `python -m shannon.mcp_server`) starts no HTTP application.

| Group | Tools |
| --- | --- |
| Pure reads (read-only hint, usable in Faustus Plan mode, with no records or files created) | `shannon_examples`, `shannon_parts`, `shannon_firmware_header`, `shannon_enclosure` |
| Checks, studies and measurement evaluations (save records) | `shannon_check`, `shannon_sensor_study`, `shannon_evaluate_measurements` |
| KiCad import from a `.net` path or netlist text | `shannon_import_kicad` |
| Records | `shannon_records` |

The plugin declares `electronics-wiring-check`, `spec-driven-development` and `verification-loop` in its skills block. Choose skills in the Hub's Skills tab. When the app has local skill copies, MCP names them on connection and offers them as `skill-<slug>` prompts. Use `skills_list` and `skill_read` to list and read them, and `skills_library` and `skills_assign` to search and assign them. `SHANNON_DATA_DIR` can point the MCP skills bridge to a different directory for these copies. `HOARD_SKILLS=0` disables the bridge.

## Project layout

| Path | Contents |
| --- | --- |
| `shannon/circuit.py`, `shannon/analysis.py` | Netlist model and DC nodal analysis |
| `shannon/design.py`, `shannon/parts.py` | Design object and board/regulator library |
| `shannon/firmware.py` | Firmware pin analysis and header generation |
| `shannon/kicad.py` | KiCad netlist import |
| `shannon/service.py`, `shannon/app.py`, `shannon/static/` | Service, HTTP API and web page |
| `shannon/mcp_server.py` | MCP server |
| `shannon/hoard_link/` | Shared Hoard family code |
| `tests/` | Test suite. Two tests compile generated C99 headers with `gcc` or `cc` and skip when neither command is available. |
| `docs/` | Research notes (Spanish) |

## Credits

Python with NumPy; the generated header is plain C99.
