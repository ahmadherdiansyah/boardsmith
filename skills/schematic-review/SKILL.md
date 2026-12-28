---
name: schematic-review
description: Review a finished schematic before layout, on what an electrical rule check (ERC) cannot see. Finds enable and reset pins without a defined level, MOSFET gates that float, missing or too strong I2C pull-ups, wrong USB-C CC resistors, too much capacitance on VBUS, op-amps that drive a cable directly, signals into unpowered chips, relay coils without a diode, supplies outside a part's range, inrush current, and what happens when the power is pulled. Every rule names the page of its paper, specification or manufacturer note. Reads KiCad and EasyEDA Pro projects and Protel netlists. Use for "cek skematik", "review skematik", "audit rangkaian", "apakah rangkaiannya benar", "sudah aman lanjut ke layout", "arus inrush", "kalau kabel dicabut", "pull-up I2C berapa", schematic review, design review, power-loss or hold-up questions. Read-only. For copper use pcb-judge; for choosing parts use part-judge.
---

# Schematic review

An ERC proves that pins are connected. It does not prove that they are
connected the way the datasheet asks. This skill does the second check: a
script for the patterns that repeat on every board, then the datasheets for
everything else.

## Guardrails

- **Read-only.** Never change the schematic from here. Give each change as an
  instruction and ask before anyone applies it.
- **No number without a page.** Limits come from
  [schematic-method](references/schematic-method.md) or from the part's own
  datasheet with its page. Forum advice and memory do not count. No source: say so.
- **The part's datasheet wins** over any general rule here.
- **A finding is a question.** Open the datasheet before you call it a fault. A
  missing pull-up may sit inside the chip or on a module.
- **An empty list is not approval.** Read out the "Not judged" part every time.

## Workflow

### 1. Run the script

~~~bash
S=~/.claude/skills/schematic-review/scripts
python3 $S/sch_review.py PROJECT            # .kicad_sch, .net, EasyEDA Pro folder/.eprj3/.esch2, Protel 2
~~~

Exit 1 means at least one high finding, 2 means that the file could not be read.
Run the editor's own ERC or DRC too; this script does not replace it.

### 2. Give it what the drawing does not hold

Look these up in the datasheets, then run again:

~~~bash
python3 $S/sch_review.py PROJECT --limits limits.json \
    --fall 3V3=3.3:3.0:31m:3.3m \
    --rise 5V=5:1m:0.5 \
    --volt VSYS=4.2
~~~

- `limits.json`: the supply range of each chip, with datasheet and page. Copy
  [the example](examples/limits.example.json). A range without a source is refused.
- `--fall NET=from:to:amps:seconds`: how long the rail must last after the
  power goes. Ask which part must act before that: a mute, a relay, a memory write.
- `--rise NET=volts:seconds:amps`: rise time, and what the source can give.

### 3. Read the datasheets

Go through "Check by hand" in [schematic-method](references/schematic-method.md).
Do it chip by chip: put the typical application circuit next to the netlist and
compare every pin number. Pins shown as `open on purpose` need the same look.

### 4. Calculate what is close

~~~bash
python3 $S/sch_calc.py pullup  --vdd 3.3 --cap 200p --mode fast --ohm 1.5k
python3 $S/sch_calc.py holdup  --cap 220u --from 5 --to 4 --amp 0.1 --need 3m
python3 $S/sch_calc.py inrush  --cap 47u --volt 3.3 --time 1m --max 0.5
python3 $S/sch_calc.py crystal --mhz 8 --esr 80 --c0 7p --cl 10p --gm 25m
python3 $S/sch_calc.py gate    --vth 1 --cgd 100p --slew 1M --ohm 10k
python3 $S/sch_calc.py riso    --fc 1M --load 1n
python3 ~/.claude/skills/schematic-review/tests/selfcheck.py   # verify the scripts themselves
~~~

### 5. Report

One row for each finding: the part and net, what is wrong, the source with its
page, one action, and whether you confirmed it in the datasheet or it is still
open. Then list what was not judged. Keep a manufacturer's note, a
specification and a preprint apart; they are not the same evidence.

## Reference map

| Topic | File |
|---|---|
| Rules with their basis, hand checks, formulas, sources, errors found in them | references/schematic-method.md |
| Review script and its options | scripts/sch_review.py |
| Calculator | scripts/sch_calc.py |
| Reader for KiCad, EasyEDA Pro and Protel 2; also prints a netlist as JSON | scripts/sch_netlist.py |

## What this does not prove

- That the circuit works. Nothing is simulated.
- That a pin number or a pin name in the symbol is right. The script believes
  the symbol; only the datasheet can tell.
- Anything about a part whose pins have no useful names. The script finds roles
  by pin name, net name and reference letter, so an odd name hides a fault.
- RF matching, analog accuracy, loop stability of a converter, EMC and ESD. For the
  numbers use rf-design, sensor-adc, power-supply-design and emc-esd.
