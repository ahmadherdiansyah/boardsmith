---
name: stackup-impedance
description: >-
  Design a PCB stackup and its controlled impedances: choose layer count,
  dielectrics and copper weights; compute microstrip/stripline Z0 and
  differential Zdiff; solve for trace width or pair gap; and produce the
  fabrication notes and coupon spec. Universal: works from a stackup YAML or
  from layer parameters, with no project-specific paths. Use when asked to
  design a stackup, hit 50/90/100 ohm, choose FR4 vs low-loss laminate, write
  impedance notes for a fab, or check whether a width can physically reach a
  target. Complements pcb-judge (checks an existing stackup) and kipi (power
  integrity).
argument-hint: "[stackup.yaml | layer parameters]"
---

# Stackup and controlled impedance

The calculator uses the IPC-2141A closed forms (cross-checked against
Hammerstad-Jensen); it is a design aid, not a field solver. Every result must
be confirmed by the fab impedance coupon or a 2D solver before sign-off.

## Guardrails

- The stackup is a fab agreement. Layer order, dielectric thickness, copper
  weight and material must be buildable by the chosen fab. Ask for its
  capability before promising a stackup.
- Do not quote an impedance as measured. The output is an estimate within the
  formula validity range; say so.
- Do not change a project PCB. This skill produces numbers and notes; it never
  edits copper or placement.
- One target per structure. A trace cannot be 50 ohm and 90 ohm at once; list
  each net class and its target.

## Workflow

### 1. Collect the constraints

- Board thickness (1.6 mm is common), layer count, copper weights.
- Dielectric material(s): FR4 for cost, low-loss laminate (Rogers, Megtron,
  Itera, Taconic) when loss/Dk stability matters.
- Impedance targets: single-ended 50 ohm, USB 90 ohm, Ethernet 100 ohm, DDR
  and SerDes per the interface spec.
- Fab minimum trace/space, annular ring, and whether it offers impedance
  coupons.

### 2. Write the stackup

Use examples/stackup-4layer.example.yaml as the shape:

~~~yaml
layers:
  - {type: copper, name: F.Cu, thickness_mm: 0.035}
  - {type: dielectric, thickness_mm: 0.2104, er: 4.4, material: FR4 prepreg}
  - {type: copper, name: In1.Cu, thickness_mm: 0.0152}
  ...
~~~

Keep it symmetrical, keep prepreg plies at or below 10 mil each, and use at
most a few prepreg types (see references/impedance-method.md).

### 3. Solve

~~~bash
S=~/.claude/skills/stackup-impedance/scripts
python3 $S/impedance.py microstrip --w 0.38 --h 0.2104 --er 4.4 --t 0.035
python3 $S/impedance.py width --type microstrip --target 50 --h 0.2104 --er 4.4 --t 0.035
python3 $S/impedance.py diff --w 0.25 --s 0.20 --h 0.2104 --er 4.4 --t 0.035
python3 $S/impedance.py diff-gap --w 0.25 --target 90 --h 0.2104 --er 4.4 --t 0.035
python3 $S/impedance.py from-stackup stackup.yaml --layer F.Cu --target 50
python3 ~/.claude/skills/stackup-impedance/tests/selfcheck.py   # verify the calculator itself
~~~

width and diff-gap search for the value that hits the target; --json gives
machine-readable output for a report.

### 4. Check validity

The script prints warnings when w/h, t/h, w/b or Er leave the closed-form
range. Outside the range the number is a trend, not a design value; move to a
solver or a different structure.

### 5. Produce the fab notes

Fill references/fab-notes.md: stackup table, per-class impedance targets and
tolerance (typically +/-10 percent, +/-5 percent if the fab offers it), coupon
requirements, material, finish, and the note that the fab must confirm with
its own coupon. Put it next to the fabrication drawing, not in chat only.

## What the formulas cover

| Structure | Form | Validity |
|---|---|---|
| Microstrip | IPC-2141A: 87/sqrt(Er+1.41)*ln(5.98h/(0.8w+t)) | 0.1 < w/h < 2, t/h < 0.2, 1 < Er < 15 |
| Stripline | IPC-2141A: 60/sqrt(Er)*ln(4b/(0.67*pi*w*(0.8+t/w))) | w/b < 0.35 |
| Differential | Zdiff ~ 2*Z0*(1 - 0.48*exp(-0.96*s/h)) | loosely coupled approximation |

They do not model solder mask, copper roughness, glass weave, or reference
plane discontinuities. For 90/100 ohm pairs at high speed, use a 2D solver and
the fab coupon.

## Reference map

| Topic | File |
|---|---|
| Stackup design, materials, formulas, coupon | references/impedance-method.md |
| Fabrication-note template | references/fab-notes.md |
| Example stackup | examples/stackup-4layer.example.yaml |

## What this does not prove

- That the fab can hold the tolerance on your panel.
- That the finished trace is 50 ohm after etch, mask and roughness.
- That the interface works: impedance is one budget item, not the whole SI
  sign-off (use pcb-judge for routing rules and a solver/bench for eyes).
