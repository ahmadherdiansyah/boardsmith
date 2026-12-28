---
name: emc-esd
description: Design against electromagnetic interference and static discharge on a PCB: FCC Part 15 limits, how high a test goes, harmonics of a clock edge, field of a current loop or a cable, choice and layout of protection diodes (TVS), grounding and filtering at connectors. Calculators and rules, each with the page of its law, tutorial or manufacturer note. Use when a product has clocks, switching regulators, cables or connectors that people touch, before an EMC test, or for "lolos EMC", "interferensi", "radio terganggu", "board mati kena listrik statis", "pilih TVS", "proteksi USB", ferrite bead, common mode, shield, radiated emission. Read-only for the PCB. An estimate, not a test result; for a scan of KiCad files kicad-happy:emc can help.
---

# EMC and ESD

Most emission faults are a loop that is too large or a cable that carries a few
microamperes it should not. Most ESD damage is a protection diode with a long
way to ground. This skill estimates each, and says where every number comes from.

## Guardrails

- **No number without a page.** Every formula and limit here is in
  [emc-method](references/emc-method.md) with its source. If you need one that is not
  there, take it from the part's datasheet and cite the page, or say that you
  have no source. Forum advice and memory do not count.
- **The part's own datasheet wins** over any general rule here.
- **Keep the source's kind visible.** A journal result, a law, a book and a
  manufacturer's note about its own chip are not the same evidence.
- **Ask for missing inputs; do not guess them.** Mark an assumed one as assumed.
- Read-only for the PCB. Give the change as an instruction.
- The limits here are the US ones (FCC Part 15). Other countries have their own
  tables. Say which law a number is from, and never call a board compliant.

## Workflow

### 1. Collect the inputs

Every clock and switching frequency with its edge time and voltage; every
connector and cable with its length; which contacts a person can touch; whether
the product runs on mains or only on batteries; every radio on the board. For a
protection diode: working voltage, capacitance, breakdown voltage, dynamic
resistance. For the chip behind it: absolute maximum.

### 2. Calculate

~~~bash
C=~/.claude/skills/emc-esd/scripts/emc_calc.py
python3 $C upto      --mhz 133                                         # how high the test goes
python3 $C limit     --mhz 150 --level 38 --cls b                      # radiated limit, dBuV/m
python3 $C mains     --mhz 0.3 --cls b                                 # conducted limit, mains products
python3 $C harmonics --amp 3.3 --mhz 50 --tr 1n --n 5                  # what the edge contains
python3 $C loop      --mm2 100 --ma 2 --mhz 250                        # field of that loop
python3 $C cable     --ua 5 --mm 1000 --mhz 50                         # field of a cable
python3 $C tvs       --bus usb2 --vrwm 5 --signal 3.3 --pf 0.7 --clamp 9 --absmax 12
python3 $C esd       --kv 8 --nh 1 --vbr 6 --rdyn 0.5                  # why the path to ground must be short
python3 ~/.claude/skills/emc-esd/tests/selfcheck.py   # verify the calculator itself
~~~

Exit 1 means that a sourced or given limit is broken; the line with `!` says
which. Exit 2 means that the input makes no sense. Each answer ends with its
source: carry it into your reply.

Chain them: `harmonics` gives the voltage at one frequency, divide it by the
line's impedance for the current, and put that into `loop`. Above 377 ohm give
`--volt` as well.

### 3. Check the schematic and the layout

Walk through the tables in [emc-method](references/emc-method.md): protection at
every connector, the diode's way to ground, loops, planes, unused inputs. For a
finished layout run pcb-judge too: its rules cover return paths and ESD order.

### 4. Report

Sort by margin, worst first. For each: net, frequency, estimate, limit with its
source, and one action. Say that these are estimates of single sources.

### 5. Measure on the first board

A near-field probe over the board, a current clamp around each cable, then a
pre-test in a laboratory. An ESD gun only on a board that may die.

## Symptom table

| Symptom | Look first at |
|---|---|
| Radiates at multiples of one clock | `harmonics`, then `loop`; a series resistor slows the edge |
| Only fails with the cable plugged in | `cable`: common-mode current, filter at the connector |
| Own radio is deaf | switching regulator or display clock near the antenna; compare with it switched off |
| Port dies after touching it | `tvs`, `esd`: position, via to ground, capacitance |
| USB does not work with the diode fitted | `tvs --bus`: too much capacitance |

## Reference map

| Topic | File |
|---|---|
| Rules, formulas, sources with links, errors found in the sources | references/emc-method.md |
| Calculator | scripts/emc_calc.py |

## What this does not prove

- That the product passes. Only a test in a laboratory shows that.
- The sum of many sources, slots in planes, resonances of the case.
- That a chip survives: `esd` is a straight-line model of the first nanosecond.
