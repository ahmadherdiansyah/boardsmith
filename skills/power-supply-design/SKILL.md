---
name: power-supply-design
description: Design and check the power supply of a PCB: buck, boost, inverting and linear (LDO) regulators, coil, input and output capacitors, feedback divider, LC input filter and its stability, hot plugging and load steps. Calculators and rules, each with the page of its journal or manufacturer note. Use when a board has a switching regulator, LDO or an input from a cable or adapter, when choosing an inductor or capacitor, or for "hitung buck", "pilih induktor", "ukuran kapasitor input", "regulator panas", "tegangan drop", "supply berisik", "regulator rusak saat dicolok", ripple, overshoot, dropout, brownout. Read-only for the PCB. For the copper use kipi and pcb-judge, for the heat path thermal-design.
---

# Power supply design

Most supply faults come from five places: a coil that saturates, an input
capacitor that is smaller than its label, a linear regulator that overheats, an
input filter that rings, and a cable that is plugged in live. This skill puts a
number on each, and says where every number comes from.

## Guardrails

- **No number without a page.** Every formula and limit here is in
  [power-method](references/power-method.md) with its source. If you need one that is not
  there, take it from the part's datasheet and cite the page, or say that you
  have no source. Forum advice and memory do not count.
- **The part's own datasheet wins** over any general rule here.
- **Keep the source's kind visible.** A journal result, a law, a book and a
  manufacturer's note about its own chip are not the same evidence.
- **Ask for missing inputs; do not guess them.** Mark an assumed one as assumed.
- Read-only for the PCB. Give the change as an instruction.

## Workflow

### 1. Collect the inputs

For every rail: input range, output voltage, load current (normal and peak),
the load step, and the ripple that the load tolerates. From the regulator's
datasheet: switching frequency, **minimum** current limit, reference voltage,
feedback pin current, dropout, thermal resistance, and its recommended coil and
capacitors. From the capacitors: the capacitance left at the working voltage.

### 2. Calculate

~~~bash
C=~/.claude/skills/power-supply-design/scripts/pwr_calc.py
python3 $C buck    --vin 12 --vout 3.3 --iout 2 --fs 500k --l 10u --ilim 3.5 --cout 22u --dv 30m
python3 $C boost   --vin 3 --vout 5 --iout 0.5 --fs 1M --ilim 2       # with the lowest input voltage
python3 $C invert  --vin 12 --vout 3.3 --fs 2.5M --l 2.2u --ilim 1.3  # negative rail from a buck chip
python3 $C ldo     --vin 5 --vout 3.3 --iout 0.3 --theta 60 --ta 50 --tjmax 125 --dropout 0.3
python3 $C divider --vout 3.3 --vref 0.8 --ifb 100n                   # feedback resistors
python3 $C cin     --vin 12 --vout 1.2 --iout 6 --fs 600k --cap 10u   # input capacitor and its RMS current
python3 $C bulk    --step 2 --vin 12 --vout 3.3 --l 560n --dv 0.1     # a sudden load
python3 $C emi     --ripple 0.1 --limit 56 --fs 800k --cin 20u --l 1u # LC filter in front
python3 $C stable  --vin 9 --watt 10 --l 4.7u --c 10u --r 0.05        # does that filter oscillate?
python3 $C hotplug --vin 12 --l 1u --c 10u --r 0.1 --max 18           # a live cable
python3 ~/.claude/skills/power-supply-design/tests/selfcheck.py   # verify the calculator itself
~~~

Exit 1 means that a sourced or given limit is broken; the line with `!` says
which. Exit 2 means that the input makes no sense. Each answer ends with its
source: carry it into your reply.

Run the switching regulators at both ends of the input range: the coil current
of a buck is worst at the highest input, that of a boost at the lowest.

### 3. Check the schematic and the layout

Walk through the tables in [power-method](references/power-method.md). Compare
every coil's saturation current with the peak that was calculated, and every
capacitor with its value **at the working voltage**, not with its label.

### 4. Report

For each rail: the number, the limit, the source with its page, and one action.
List apart what needs a datasheet and what only a measurement can answer.

### 5. Measure on the first board

Ripple at full load with a short ground spring, the load step, the start at the
lowest input, the input pin while the cable is plugged in, and the temperature
of coil and chip after they settle.

## Symptom table

| Symptom | Look first at |
|---|---|
| Resets when a load switches on | output capacitor at its real value, `bulk`, coil saturation |
| Regulator hot | `ldo`: input minus output, times current |
| Chip dies when the cable goes in | `hotplug`, TVS diode at the input |
| Oscillates only with the filter, or on a long cable | `stable` |
| Output voltage is slightly off | `divider`: resistors too large for the pin current |
| Works on 5 V, not on a low battery | dropout, or the peak current of the boost |

## Reference map

| Topic | File |
|---|---|
| Rules, formulas, sources with links, errors found in the sources | references/power-method.md |
| Calculator | scripts/pwr_calc.py |

## What this does not prove

- That the control loop is stable. That needs the chip's own tool or a measurement.
- Efficiency: `--eff` is an input here, not a result.
- That the supply passes EMC; see emc-esd.
- The loss in copper (kipi) or the real temperature (thermal-design, then a measurement).
