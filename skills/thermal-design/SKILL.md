---
name: thermal-design
description: >-
  Estimate and design the thermal path of a PCB: power loss, junction rise,
  board copper area, thermal vias, airflow and enclosure effects, and the
  measurement plan. Universal calculators for board area, via thermal
  resistance, IPC-2152 current rating and junction temperature, grounded in
  JESD51, TI AN-2020 and thermal-via papers. Use when asked about thermal,
  heatsink, junction temperature, "panas", theta_JA, thermal vias, copper
  spreading, or whether a part survives at load. Estimates, not a simulator.
argument-hint: "[part or rail]"
---

# Thermal design

Thermal design starts from a loss budget and a datasheet, not from a copper
pour. This skill turns power, theta values and geometry into an estimate and a
test plan, and says clearly what is not proven.

## Guardrails

- theta_JA is not a material constant: it depends on board size, copper, airflow
  and mounting. Use the datasheet conditions (JESD51) and say which.
- Do not invent power losses; get them from the datasheet efficiency, the
  measured input/output, or a loss calculation.
- These are steady-state estimates for natural convection. A real enclosure,
  airflow or heat sink needs simulation or measurement.
- Read-only for the PCB: design advice and numbers, no copper edits.

## Workflow

### 1. Loss budget

For each hot part: input power, output power, efficiency or quiescent current,
and the share dissipated in the package versus the board.

Judge the **worst corner, not the typical one**: highest input voltage, highest
load current from the datasheet's maximum column, and hottest air, all three at
once. A regulator that looks fine at 5.0 V can go over its limit at 5.25 V.

### 2. Datasheet thermal data

Extract theta_JC, theta_JA and the test board/airflow conditions. If only
theta_JA is given, treat it as a board-specific number, not a package property.

### 3. Estimate

~~~bash
S=~/.claude/skills/thermal-design/scripts
python3 $S/thermal_calc.py area --power 2 --dt 40 --theta_jc 5
python3 $S/thermal_calc.py via --drill 0.3 --plating 0.025 --length 1.6 --count 16
python3 $S/thermal_calc.py current --width 1.0 --copper 0.035 --dt 10
python3 $S/thermal_calc.py junction --power 2 --theta_ja 25 --ambient 40
python3 $S/thermal_calc.py ldo --vin 5:5.25 --vout 3.3 --amps 0.13:0.21 --ambient 25:40 --theta_ja 188 --limit 125   # exit 1 = worst corner over
python3 ~/.claude/skills/thermal-design/tests/selfcheck.py   # verify the calculator itself
~~~

- area: board area for a delta-T with copper on both sides (TI AN-2020).
- via: one via and an array, from the plated annulus and copper conductivity.
- current: IPC-2152 curve fit (ECSS D.2) for a width/copper/delta-T.
- junction: ambient + P*theta.
- ldo: the same for a linear regulator, typical and worst corner side by side.

When the worst corner is within about 20 C of the limit, or several hot parts
share the board, solve the real copper with kipi (`solve.py heat`).

### 4. Design the path

- Spread copper from the thermal pad; connect to inner planes with vias.
- Use a via array under the pad; more vias, shorter path, lower resistance.
- Keep the heat away from temperature-sensitive parts (references, crystals,
  sensors).
- Consider airflow and enclosure; a bench-open board is not the product.
- Thermal relief is for solderability, not for heat spreading; do not starve
  the only heat path.

### 5. Measure

Thermocouple or thermal camera at steady state, at the worst load and ambient,
with the enclosure fitted. Record the instrument, ambient and load. A junction
temperature is inferred, not measured, unless the part has a thermal diode.

## Reference map

| Topic | File |
|---|---|
| Sources, formulas, JESD51 conditions, design rules | references/thermal-method.md |
| Calculator | scripts/thermal_calc.py |

## What this does not prove

- That the part stays below its limit in the enclosure at 40 C ambient.
- That the solder joint and PCB laminate survive thermal cycling.
- That the airflow path in the product matches the bench.
