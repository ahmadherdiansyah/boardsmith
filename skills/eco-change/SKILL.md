---
name: eco-change
description: >-
  Run an engineering change order (ECO) on a PCB project: record what changes
  and why, check the affected refs/nets/files, diff two BOMs, verify that every
  gate (schematic, netlist, PCB, BOM, firmware, docs) has evidence, and keep a
  rollback. Universal: works with any KiCad/BOM project through CLI paths and a
  YAML record; no project-specific assumptions. Use when asked to change a
  board after release, "ECO", "revisi board", "ganti part", "sinkron skema-PCB-
  BOM", "kenapa BOM beda", or to audit whether a change touched everything it
  should. It validates the record and artifacts; it never edits the project.
argument-hint: "[change.yaml] [--old-bom a.csv --new-bom b.csv] [--board board.kicad_pcb]"
---

# Engineering change order

A change is not done when the schematic is saved. It is done when the affected
artifacts agree, the verification evidence exists, someone approved it, and it
can be rolled back. This skill makes that record explicit and checks it.

## Guardrails

- **Read-only.** The checker validates files and BOMs; it does not edit the
  project, run commands from the record, or approve anything.
- **The record is the contract.** No id, reason, affected items, verification,
  rollback or approval means the change is not ready.
- **Do not silently change a released board.** A change that alters form, fit,
  function or a documented contract needs a revision and an ECO.
- **Commands in the record are evidence, not automation.** The checker never
  executes them; a human or CI runs them and records the status.
- **One change, one record.** Split unrelated edits so a rollback is possible.

## Workflow

### 1. Write the record

Copy examples/eco.example.yaml and fill it:

~~~yaml
id: ECO-001
title: Replace the 3V3 LDO for dropout margin
reason: old part drops out at 3.3 V / 0.8 A over temperature
owner: <name>
date: 2026-12-13
class: electrical        # electrical | mechanical | firmware | documentation | mixed
affected:
  refs: [U5, C10]
  nets: [3V3]
files:
  - path/to/board.kicad_sch
  - path/to/board.kicad_pcb
  - path/to/design-db.json
verification:
  - check: netlist integrity
    command: python3 tests/check_netlist_integrity.py   # the project's own checker (example)
    status: pass
  - check: PCB DRC
    command: kicad-cli pcb drc --exit-code-violations
    status: not-run
rollback: revert the commit and restore the previous BOM
approvals:
  - reviewer: <name>
    date: 2026-12-13
~~~

### 2. Check the record and the diff

~~~bash
S=~/.claude/skills/eco-change/scripts
python3 $S/eco_check.py --record change.yaml
python3 $S/eco_check.py --record change.yaml --old-bom old.csv --new-bom new.csv
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3   # KiCad's Python (has pcbnew)
$KPY $S/eco_check.py --record change.yaml --board board.kicad_pcb    # --board needs KiCad's Python
python3 $S/eco_check.py --record change.yaml --refs-file refs.txt  # no KiCad: one ref per line
python3 ~/.claude/skills/eco-change/tests/selfcheck.py              # verify the checker itself
~~~

The checker validates required fields, class, verification statuses, rollback
and approvals, diffs the BOMs by ref (added/removed/changed) and warns when a
changed ref is not listed under affected.refs. With a KiCad board (pcbnew) it
also checks that affected refs exist.

### 3. Run the gates

Use references/verification-matrix.md. Minimum for an electrical change:
schematic ERC, netlist/PCB consistency, DRC, BOM reconciliation, firmware pin
map if a pin/net moved, and the docs/website data derived from the netlist.
Record pass/fail/waived and the command used.

### 4. Approve and commit

- Reviewer signs the record, not just the diff.
- Commit message names the ECO id; the record lives with the project.
- Tag or note the revision so the next build is unambiguous.

### 5. Rollback

State how: revert commit, restore BOM, re-run the same gates. A change without
a rollback path is an experiment, not an ECO.

## Change classes and gates

| Class | Typical artifacts | Minimum gates |
|---|---|---|
| electrical | schematic, PCB, BOM, design DB, firmware pin map | ERC, netlist/PCB, DRC, BOM diff, firmware build |
| mechanical | PCB outline, footprint, enclosure, docs | DRC, mechanical fit, render/asset refresh |
| firmware | pin map, drivers, variant header | firmware build, host tests, pin contract |
| documentation | docs, diagrams, website data | docs build/check, link/asset freshness |
| mixed | several of the above | union of the gates, one record |

## Reference map

| Topic | File |
|---|---|
| ECO process, impact analysis, approvals, rollback | references/eco-process.md |
| Gate matrix per change class | references/verification-matrix.md |
| Record example | examples/eco.example.yaml |

## What this does not prove

- That the new part is in stock or has the right lifecycle (use part-judge/bom).
- That the change meets its electrical or thermal target (simulate/measure).
- That the reviewer actually reviewed; the record only shows who signed.
