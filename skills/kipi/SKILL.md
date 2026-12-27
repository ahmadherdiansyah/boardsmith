---
name: kipi
description: >-
  Create and run KiPI power-integrity analyses for a KiCad board: DC IR drop,
  current density, via current and electro-thermal, AC PDN impedance, and
  coupled noise. Covers extracting a board snapshot, writing and validating a
  .kipi-setup.yml (VRMs, loads, series links, capacitors), launching the app or
  the KiCad plugin, solving, and reading the report. Use when asked to run
  KiPI, "cek IR drop", "power integrity", "current density", "PDN impedance",
  "coupled noise", "buat setup kipi", or to model a power tree before
  fabrication. Analysis is read-only for the PCB; KiPI's zone refill is not.
argument-hint: "[board.kicad_pcb | board.kipi.json.gz]"
---

# KiPI power integrity

KiPI is a 2.5D FEM power-integrity
simulator. It reads a KiCad board through the IPC API (or a saved snapshot,
ODB++ or HyperLynx file), solves the copper network, and reports:

- **DC:** IR drop and PASS/FAIL per load, current density, power density, via
  current, and optionally electro-thermal temperature.
- **AC:** PDN impedance over frequency against a target.
- **Noise:** coupled noise from an aggressor to victim nets.

## Guardrails

1. **The PCB is the user's.** Never route, move parts or save a modified board.
2. **Zone refill is a write.** KiPI's "Refill zones" option (default on in the
   plugin) refills zones inside KiCad before extracting. Turn it off, or work
   on a disposable copy, unless the user explicitly wants the project board
   refilled and saved. If the project's CLAUDE.md, AGENTS.md or profile forbids saving
   zone refills, that rule wins even when the user asks casually.
3. **Do not invent currents, tolerances or target impedances.** They come from
   the datasheet, the project's design database (if it has one) or a stated
   design budget.
   A setup full of guesses produces a confident wrong answer.
4. **Write experiment files to a copy or /tmp**, not next to the project board,
   unless the user asks. KiPI saves <board>.kipi-setup.yml and reports next
   to the board.

## Install and launch

KiPI needs Python 3.10-3.13 and its own environment (about 254 MB on first
install). The launcher asks before installing; do not start that silently.

~~~bash
KIPI_SRC=${KIPI_SRC:-~/Downloads/KiPI}        # where the KiPI release was unpacked (not KIPI_HOME: KiPI uses that for its environment)
cd "$KIPI_SRC"
python3 kipi_launcher.py                      # standalone, installs on first run
python3 kipi_launcher.py BOARD.kicad_pcb      # open a board directly
python3 -m kipi --snapshot BOARD.kipi.json.gz # if the environment is ready
~~~

KiCad plugin: install the folder (or the zip) through KiCad's Plugin and
Content Manager, then use the KiPI toolbar button on a PCB. On macOS KiCad's
Python 3.9 cannot run KiPI; the launcher hands off to KiPI's own environment.

## Workflow

### 1. Establish the question

Which rails, what load currents, what voltage tolerance and what target
impedance? Read the project's design database or design notes (CLAUDE.md or AGENTS.md
says where, if anywhere) and the relevant
datasheets. State the rail budget before solving; the PASS/FAIL comes from the
load tolerance in the setup.

### 2. Get a board snapshot

- From a running KiCad with the plugin: **Save snapshot...**, or
  KIPI_HOST=plugin python -m kipi --dump /tmp/board.kipi.json.gz.
- From an ODB++ job or HyperLynx file: keep it next to the board with the same
  stem (Board.zip / Board.hyp); the setup is shared.
- The snapshot freezes the board KiPI will solve; record which revision it is.

### 3. Inspect and create the setup

~~~bash
S=~/.claude/skills/kipi/scripts
python3 $S/snapshot_info.py /tmp/board.kipi.json.gz
python3 $S/make_setup.py /tmp/board.kipi.json.gz -o /tmp/board.kipi-setup.yml --nets auto
python3 $S/validate_setup.py /tmp/board.kipi-setup.yml --snapshot /tmp/board.kipi.json.gz
~~~

make_setup.py copies the default settings block and selects power-like nets;
it does **not** invent loads. Fill VRMs, loads and links (schema in
references/setup-schema.md), then validate again. Place the final setup next to
the board as <board-stem>.kipi-setup.yml if KiPI should pick it up.

### 4. Solve and report

**From the terminal** (no window, KiPI 1.0.2; `solve.py --help` for all options):

~~~bash
V=$S/solve.py
python3 $V snapshot odb.tgz board.kipi.json.gz --expect-layers 4       # not from KiCad: check nothing was lost
python3 $V stackup board.kipi.json.gz SETUP.yml --mm .035,.2104,.0152,1.065,.0152,.2104,.035 \
    --er 4.4,4.6,4.4 --material "7628,FR4 core,7628"                    # the fab's stackup, saved in SETUP.yml
python3 $V dc   board.kipi.json.gz SETUP.yml
python3 $V heat board.kipi.json.gz SETUP.yml --ambient 40 --set "VIN=5.25" --theta U2=54.1:125
python3 $V ac   board.kipi.json.gz SETUP.yml "U2 3V3"                   # needs caps and probes in SETUP.yml
~~~

For every run you keep, add `--json analysis/kipi/NAME.result.json --report`. It also writes KiPI's own report
(`NAME.kipi-report.html`, with the 3D view) and its voltage, current, temperature or impedance maps (`NAME-maps/`);
pcb-dashboard shows all of them. Numbers alone are not enough for the user to check the result. Keep the worst case, not
only the nominal one. Explain each KiPI warning: locate a "copper island" before calling it harmless.

Judge heat at the worst corner: highest input voltage, maximum load current,
hottest air. Independent cases can run side by side, two or three at a time.

**In the window**, for maps and the HTML report: open the board or snapshot in KiPI, confirm the net selection and Solve tab,
then **Solve all**. **Report** writes HTML (or PDF, per report_format) next to
the board. In the plugin, **Load from KiCad** re-reads after edits.

### 5. Read the results

Use references/interpreting-results.md. In short: PASS/FAIL is the load
tolerance; IR drop is judged against the rail budget; current density against
IPC-2152 temperature rise (not a made-up A/mm2 limit); via current against the
setup's via limit; AC |Z| against the target; noise against the victim's noise
margin.

### 6. Handoff

Record the setup file, snapshot, report path, KiPI version, net/load list and
the assumptions. Say plainly which numbers are simulation, which are datasheet
limits, and which still need bench measurement.

## Setup rules that bite

- KiPI puts a load's heat on its supply pin and a regulator's on its output pin.
  On a small pin that shows a false hot spot. `solve.py heat` spreads it over the
  thermal pad, or over the connected pins. Before believing a hot spot, look at
  what sits there: an unconnected pin or a single fine pin means the model, not
  the board.
- A power rail through a resistor, ferrite or inductor needs a link, or the part
  behind it is unsupplied.

- Pins are **strings** in YAML: pins: ['1', '2'], not [1, 2].
- VRM kind is one of source, ldo, smps, isolated - not "switcher".
- Both sides of a series link must be selected power nets.
- A ref/net/pin that does not exist makes KiPI reject or ignore the entry; the
  validator catches it against a snapshot.
- Zone fills are what KiPI solves. If the fill in the file is stale, the answer
  is stale; filling is a user action, not something to do silently.

## Reference map

| Topic | File |
|---|---|
| YAML schema, PinRef, VRM/load/link fields, defaults | references/setup-schema.md |
| Install, launch, snapshot, report, logs, troubleshooting | references/run-recipes.md |
| Terminal solver: DC, heat, AC, snapshot, stackup | scripts/solve.py, tests/selfcheck.py |
| What the numbers mean and when to escalate | references/interpreting-results.md |
| Starter setup with defaults | examples/setup-template.yml |

## What KiPI does not prove

- It is not a thermal chamber, an EMC scan or an impedance measurement.
  Electro-thermal is a model with stated assumptions; |Z| is simulated, not
  measured. Bench or fab data still owns sign-off.
- DC accuracy depends on the copper it sees (zone fills, via plating, stackup
  resistivity). Check those inputs before trusting a marginal PASS.
