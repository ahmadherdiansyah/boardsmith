---
name: battery-design
description: Design and check the lithium battery part of a PCB: charge current and termination, cold and hot charging limits, protection thresholds, charger heat, power path, run time, standby drain, and voltage sag under load. Calculators and rules, each with the page of its journal or manufacturer note. Use when a board has a Li-ion, LiPo, 18650 or LiFePO4 cell, a charger IC (TP4056, MCP738xx, BQ) or a fuel gauge, or for "baterai cepat habis", "berapa lama tahan", "arus charge aman", "charger panas", "baterai kembung", "mati padahal baterai masih ada", run time, sleep current, deep discharge. Read-only for the PCB. Estimates, not a safety approval.
---

# Battery design

A lithium cell is the one part on the board that can burn. The limits come
first here, then run time. Every number says where it comes from.

## Guardrails

- **No number without a page.** Every formula and limit here is in
  [battery-method](references/battery-method.md) with its source. If you need one that is not
  there, take it from the part's datasheet and cite the page, or say that you
  have no source. Forum advice and memory do not count.
- **The part's own datasheet wins** over any general rule here.
- **Keep the source's kind visible.** A journal result, a law, a book and a
  manufacturer's note about its own chip are not the same evidence.
- **Ask for missing inputs; do not guess them.** Mark an assumed one as assumed.
- Read-only for the PCB. Give the change as an instruction.
- **Safety limits are not negotiable.** Never suggest charging below 0 C, above the
  cell's voltage, or without a protection circuit, also not "for a test".
- A cell that is swollen, was crushed or was discharged below about 2 V: do not
  charge it again.

## Workflow

### 1. Collect the inputs

The **cell's datasheet**: capacity, charge voltage and its tolerance, largest
charge and discharge current, end voltage, temperature range, and whether it has
a protection circuit inside. The charger's datasheet: current, termination,
timer, NTC input. The load: current in each state and how long it lasts,
measured if a board exists.

### 2. Calculate

~~~bash
C=~/.claude/skills/battery-design/scripts/bat_calc.py
python3 $C charge  --mah 1000 --ma 500 --temp 5                      # current against capacity and temperature
python3 $C protect --over 4.3 --under 2.4 --vcharge 4.2 --cutoff 3.0  # protection chip, charger and load
python3 $C heat    --vin 5.25 --vbat 2.85 --ma 500 --theta 50 --ta 40 --tjmax 125  # linear charger
python3 $C runtime --mah 1000 --load 250m:2 --load 50u:58 --use 0.8   # amps:seconds, repeated
python3 $C idle    --mah 1000 --ua 40                                 # what drains it while off
python3 $C sag     --v 3.6 --ohm 0.15 --amp 2 --vmin 3.3              # does a pulse reset the board?
python3 ~/.claude/skills/battery-design/tests/selfcheck.py   # verify the calculator itself
~~~

Exit 1 means that a sourced or given limit is broken; the line with `!` says
which. Exit 2 means that the input makes no sense. Each answer ends with its
source: carry it into your reply.

`--use` is the share of the capacity that the product really gets, after the
cutoff voltage, cold and age. 0.8 is only this tool's start value, not a
sourced number: replace it with the cell's own curves.

### 3. Check the schematic and the layout

Walk through the tables in [battery-method](references/battery-method.md):
charger, power path, protection, temperature sensor. Look at everything that
stays connected while the product is off.

### 4. Report

Safety findings first, then run time. For each: the number, the limit, the
source with its page, and one action.

### 5. Measure on the first board

Charge voltage and end current with a full cycle, the charger's temperature,
the current while off, and the battery pins during the largest pulse.

## Symptom table

| Symptom | Look first at |
|---|---|
| Resets with charge left | `sag`: cell, protection, connector; then the regulator's dropout |
| Never reaches "full" | the load hangs on the cell while charging: power path |
| Empty after weeks on the shelf | `idle`: divider, pull-ups, regulator |
| Charger very hot, or slow | `heat`: linear charger with a nearly empty cell |
| Loses capacity in a cold place | charging below 10 C: `charge --temp` |
| Percent display is wrong on LiFePO4 | flat voltage curve: count charge instead |

## Reference map

| Topic | File |
|---|---|
| Rules, formulas, sources with links, errors found in the sources | references/battery-method.md |
| Calculator | scripts/bat_calc.py |

## What this does not prove

- That the product is safe or may be shipped. Cells and products have their own
  safety and transport tests (for example IEC 62133 and UN 38.3); none was read here.
- Run time in the cold or after years.
- That a cell without a brand meets its label.
