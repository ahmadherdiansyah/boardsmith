---
name: board-bringup
description: >-
  Plan and run the first power-up and bring-up of any PCB: rail sequence,
  current-limited supplies, expected voltages, test points, stage gates,
  thermal checks and a debug tree. Universal: takes a KiCad board and/or a
  rails YAML with the voltages and currents from datasheets, and writes a
  measurement-driven plan. Use when asked to bring up a board, "first power",
  "board dead", "power-up sequence", "test plan", "kenapa board tidak hidup",
  or before connecting a freshly assembled board to a supply. Read-only for
  the PCB; it does not modify copper or placement.
argument-hint: "[board.kicad_pcb] [--rails rails.yaml]"
---

# Board bring-up

A board is brought up by measuring one rail at a time against a budget, not by
plugging in the final supply and hoping. This skill turns the rail budget into
a sequence, supply settings, measurement table and debug tree.

## Guardrails

- **The PCB is read-only.** This skill never edits the board, schematic or
  BOM. It only reads references, nets and test points.
- **Voltages, currents and tolerances come from datasheets or a stated design
  budget.** Never invent a current limit to make a plan look complete.
- **Current-limit first.** Every first power uses a current-limited supply;
  a rail with no declared maximum is not ready to power.
- **Stop at the first failed gate.** Do not connect the next stage while a
  rail is out of tolerance or drawing excess current.
- **No "it boots" as proof.** Record voltage, current, ripple and temperature;
  a plan without measurements is a wish.

## Workflow

### 1. Collect the rail budget

For each rail: name, net, voltage, tolerance, maximum current, source/sequence,
test point, and **supply**: `external` (you connect it) or `onboard` (a regulator on
the board makes it). The script stops when it cannot tell. Put it in YAML (examples/rails.example.yaml) or JSON. If a value is
unknown, stop and read the datasheet; the script refuses to invent it.

### 2. Generate the plan

~~~bash
S=~/.claude/skills/board-bringup/scripts
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3   # KiCad's Python (has pcbnew)
$KPY $S/bringup_plan.py --board board.kicad_pcb --rails rails.yaml --out plan.md
python3 $S/bringup_plan.py --rails rails.yaml --out plan.md      # no board: any Python
~~~

--board needs pcbnew, so run it with KiCad's Python ($KPY); the script reads
the rails YAML there without PyYAML. With a KiCad board the script checks every net and test point exists, lists the
detected power nets and TP* references, and includes them in the plan. JSON
output is available with --json.

### 3. Pre-power inspection

Visual and DMM checks before any supply: solder bridges, polarity, missing
parts, rail-to-ground resistance. Record the resistance; a low value is a
fault, not a load.

### 4. Sequence the rails

**Never connect a supply to an onboard rail**: it feeds the regulator backwards and
hides whether it works. Turn it on by its enable pin and measure it.

For external rails follow the plan table: set the supply, apply the current limit (1.2x the
declared maximum), measure at the test point, record voltage and current.
Keep earlier rails on when a later rail depends on them. Stop on a failure.

### 5. Stage gates

Rails -> reset/clock -> boot -> interfaces -> thermal at load. Each gate has a
pass criterion and an evidence line in the plan. Only move on when the gate is
green.

### 6. Handoff

Attach the completed plan (measurements, screenshots, thermal photo) to the
board revision. The next person should be able to see what was measured, with
what instrument, and what failed.

## Rails file

~~~yaml
board: board name rev
rails:
  - name: 3V3
    net: 3V3
    voltage: 3.3
    tolerance_v: 0.15
    max_current_a: 0.8
    source: LDO from VBAT
    supply: onboard          # external | onboard
    enable: drive EN_3V3 high   # optional, for onboard rails
    sequence: 2
    test_point: TP2
    notes: current-limited first power
~~~

Fields: name, net, voltage, tolerance_v, max_current_a, source, supply, enable,
sequence, test_point, notes. The script computes the current limit and pass window.

## Reference map

| Topic | File |
|---|---|
| Bring-up method, safety, probing, thermal, triage | references/bringup-method.md |
| Example rails file | examples/rails.example.yaml |

## What this does not prove

- That the firmware is correct, or that the interfaces meet their specs.
- That the board survives temperature, vibration or EMC; those are separate
  tests with their own plans.
- That a marginal rail is fine because it passed once. Margin is a number, not
  a feeling.
