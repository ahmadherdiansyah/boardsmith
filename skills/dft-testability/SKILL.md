---
name: dft-testability
description: >-
  Plan design-for-test access on a PCB: test points, probe side and clearance,
  fiducials, boundary scan and bare-board test, and an audit of which nets have
  access. Universal: reads a KiCad board (or a refs list) and reports test
  points, sides, pad size, fiducials and nets without access. Use when asked
  about DFT, ICT, flying probe, bed-of-nails, test points, JTAG, "apakah board
  bisa dites", test coverage, or before releasing a board to assembly. Read-only:
  it does not add pads or edit the PCB.
argument-hint: "[board.kicad_pcb]"
---

# Design for test

Test access is designed, not discovered after assembly. This skill audits what
the board exposes and helps choose the test strategy.

## Guardrails

- Read-only. Never add or move test pads, vias or components; report what is
  missing as a handoff.
- DFT strategy depends on volume, EMS and product: ICT, flying probe and
  boundary scan have different access and cost. Do not assume ICT.
- Coverage is not "every net has a pad". Critical nets, power rails, clocks,
  resets and interfaces need access; a spare net may not.
- Test point dimensions and keepouts are fab/EMS capabilities. Confirm them;
  the 0.9 mm figure is common practice, not a universal standard.

## Workflow

### 1. Audit the board

~~~bash
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3   # KiCad's Python (has pcbnew)
$KPY ~/.claude/skills/dft-testability/scripts/dft_audit.py \
    --board BOARD.kicad_pcb --json
~~~

Reports test points (TP*/TEST*), their side, smallest pad, nets they touch,
fiducials, and nets without a test point.

### 2. Choose the strategy

| Strategy | Access | When |
|---|---|---|
| ICT / bed-of-nails | one side, probe pads/vias, tooling holes | volume, known EMS fixture |
| Flying probe | pads/vias on both sides, no fixture | prototype/low volume |
| Boundary scan (JTAG) | IEEE 1149.1 chain + header | parts that support it |
| Functional test | connectors + firmware | final verification |
| Bare-board test | netlist/test coupon | fab acceptance (IPC-9252A) |

### 3. Place access

- Put test points on one side where possible; keep probe keepout clear.
- Prefer a via or a dedicated pad over a component lead; do not probe fine-pitch
  leads.
- Keep test pads free of solder mask and legend.
- Add tooling/fiducial features the fixture needs.
- Record the net each point touches, not just the refdes.

### 4. Define coverage

List critical nets (every rail, reset, clock, boot strap, programming, key
interfaces) and the access for each. "Percent of nets" is a weak metric; a
checklist by function is reviewable.

### 5. Hand off

Give the EMS/fixture house the test-point list, side, net, expected voltage or
signal, and the pass criterion. A test point without an expected value is just
a pad.

## Reference map

| Topic | File |
|---|---|
| Standards, strategies, probe rules, coverage | references/dft-method.md |
| Audit script | scripts/dft_audit.py |

## What this does not prove

- That the fixture can probe every point at the stated clearance.
- That the test program covers the failure modes you care about.
- That a board passing ICT works in the product; functional test is separate.
