---
name: motor-load-drive
description: Design and check the circuit that drives a motor, solenoid, relay, heater or other large load from a PCB: stall current, driver chip temperature, current limit and sense resistor, MOSFET losses, gate current, false turn-on, bootstrap, snubber, and the energy a motor sends back into the supply. Calculators and rules, each with the page of its journal, datasheet or manufacturer note. Use when a board has an H-bridge, DRV88xx, BLDC or stepper driver, a power MOSFET, relay or pump, or for "driver motor panas", "MOSFET terbakar", "motor bikin reset", "pilih MOSFET", "arus stall", "resistor sense", gate resistor, ringing, shoot-through, back-EMF. Read-only for the PCB. For copper width and heat use thermal-design and pcb-judge.
---

# Motor and load drive

A motor draws its largest current when it stands still, and gives energy back
when it stops. Most driver failures come from forgetting one of the two. This
skill puts numbers on both, and says where every number comes from.

## Guardrails

- **No number without a page.** Every formula and limit here is in
  [motor-method](references/motor-method.md) with its source. If you need one that is not
  there, take it from the part's datasheet and cite the page, or say that you
  have no source. Forum advice and memory do not count.
- **The part's own datasheet wins** over any general rule here.
- **Keep the source's kind visible.** A journal result, a law, a book and a
  manufacturer's note about its own chip are not the same evidence.
- **Ask for missing inputs; do not guess them.** Mark an assumed one as assumed.
- Read-only for the PCB. Give the change as an instruction.
- Mains voltage is out of scope: spacing and isolation there have their own safety
  standards.
- A first test uses a current-limited supply and a motor that can turn freely.

## Workflow

### 1. Collect the inputs

The motor: supply voltage, **winding resistance** (measure it), rated and stall
current, inductance, what it moves. The driver or MOSFET from its datasheet:
RDS(on) hot, theta, gate charge, thresholds, maximum voltage. The rest: PWM
frequency, supply and its cable, bulk capacitance, ambient temperature.

### 2. Calculate

~~~bash
C=~/.claude/skills/motor-load-drive/scripts/mot_calc.py
python3 $C stall     --vm 12 --ohm 2 --limit 3.6                       # start and blocked motor
python3 $C driver    --amp 0.8 --rds 0.72 --theta 48 --ta 58 --tjmax 150   # chip with MOSFETs inside
python3 $C trip      --vref 3.3 --ohm 0.15 --gain 10 --rms 1.5 --watt 0.5  # limit and sense resistor
python3 $C pump      --l 1m --amp 5 --cap 100u --vm 24 --max 35        # energy that comes back
python3 $C fet       --amp 10 --rds 5m --vds 24 --on 100n --off 100n --khz 20 --theta 40 --tjmax 150
python3 $C gate      --qgd 17n --time 100n --qg 118n --khz 20 --n 6 --vdrv 12
python3 $C turnon    --vth 1.5 --cgd 100p --slew 1000 --ohm 5 --tj 100 # does a fast edge turn it on?
python3 $C bootstrap --qg 44n --vdd 12 --vf 0.6 --cap 100n --ohm 2.2
python3 $C snubber   --mhz 100 --pf 500 --v 24 --khz 20                # from the measured ringing
python3 ~/.claude/skills/motor-load-drive/tests/selfcheck.py   # verify the calculator itself
~~~

Exit 1 means that a sourced or given limit is broken; the line with `!` says
which. Exit 2 means that the input makes no sense. Each answer ends with its
source: carry it into your reply.

For a driver chip with MOSFETs inside, the first four are enough. The others are
for separate MOSFETs.

### 3. Check the schematic and the layout

Walk through the tables in [motor-method](references/motor-method.md): bulk
capacitor, sense resistor, gate tracks, ground. A relay or solenoid that is
switched by one transistor needs a way for its current when it switches off.
For the copper run pcb-judge with `--current` and thermal-design.

### 4. Report

Stall, temperature and returned energy first: these destroy parts. For each: the
number, the limit, the source with its page, and one action.

### 5. Measure on the first board

Start current, supply voltage at the driver during start and braking, ringing at
the switch node with a short ground spring, and the driver's temperature after
ten minutes at the largest load.

## Symptom table

| Symptom | Look first at |
|---|---|
| Board resets when the motor starts | `stall`, bulk capacitor at the driver, shared ground or supply |
| Driver dies when the motor brakes | `pump` |
| Driver hot or switches off | `driver`: RMS current and copper |
| Motor does not start under load | `trip` below the start current |
| Both MOSFETs burn | `turnon`, dead time |
| Ringing, or a radio nearby is disturbed | loop first, then `gate`, then `snubber` |

## Reference map

| Topic | File |
|---|---|
| Rules, formulas, sources with links, errors found in the sources | references/motor-method.md |
| Calculator | scripts/mot_calc.py |

## What this does not prove

- That the mechanics or the motor's control are right.
- The exact switching loss: measure it.
- That a stall for minutes is safe: the motor itself can burn too.
