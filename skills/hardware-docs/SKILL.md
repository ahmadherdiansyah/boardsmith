---
name: hardware-docs
description: >-
  Produce and audit the hardware documentation set for a PCB: schematic PDF,
  BOM, fabrication and assembly drawings, pinout, bring-up/test record,
  revision history and errata. Universal: templates and a checker for a docs
  folder with a configurable manifest; grounded in IEEE 315, IEC 61082-1,
  ISO 7200, IPC-2615 and the IPC design/assembly standards. Use when asked for
  documentation, pinout, test report, bring-up record, revision notes, handoff
  package, "dokumentasi board", or before releasing a design. It checks
  structure; it does not invent measurements or specifications.
argument-hint: "[docs folder]"
---

# Hardware documentation

Documentation is part of the design, not an afterthought. It must let a
different engineer build, test, debug and revise the board without asking the
original author.

## Guardrails

- Documentation must agree with the source of truth: netlist/design data, BOM
  and the measured results. Do not copy a number from memory.
- Do not invent measurements or specifications. A cell without evidence stays
  empty or says "not measured".
- Record revision, date and author on every released document.
- The checker verifies structure, not correctness; a green check is not a
  review.

## Document set

| Document | Audience | Minimum content |
|---|---|---|
| Schematic PDF | design review, debug | sheets, references, revision, title block |
| BOM | purchasing, assembly | refdes, value, MPN, qty, DNP, alternates |
| Fabrication drawing | fab | stackup, impedance, finish, class, tolerances |
| Assembly drawing | EMS | CPL, polarity, no-place, hardware, torque |
| Pinout | firmware, test | connector/pin, net, function, voltage, direction |
| Bring-up record | test, debug | rails, measurements, instruments, pass/fail |
| Test report | release | tests, limits, results, evidence |
| Revision history | everyone | rev, date, change, ECO, approval |
| Errata | users/service | known issues, workarounds, fixed-in |

## Workflow

### 1. Choose the set

A prototype may need only the schematic, BOM and bring-up record. A released
product needs the full set plus assembly/fab drawings and errata.

### 2. Generate from the source

- Pinout from the netlist/design data, not from the schematic picture.
- BOM from the design database/BOM tool.
- Fab/assembly notes from the stackup and the CPL.
- Test/bring-up records from the actual instrument readings.

### 3. Write with templates

Use references/templates/. Fill the title block, revision, date and author.
Keep tables machine-readable where possible (CSV/Markdown).

### 4. Audit structure

~~~bash
python3 ~/.claude/skills/hardware-docs/scripts/docs_check.py --dir docs/
python3 ~/.claude/skills/hardware-docs/scripts/docs_check.py --dir docs/ --manifest manifest.yaml
~~~

Default manifest expects README.md, pinout.md, test-report.md and revision.md
with the sections listed in the script. Override with your own.

### 5. Review and publish

- Compare the pinout with the netlist; compare the BOM with the design data.
- A second person reviews the release set and signs the revision.
- Archive the released set with the fabrication package.

## Reference map

| Topic | File |
|---|---|
| Standards and document principles | references/doc-standards.md |
| Templates: pinout, bring-up record, test report, revision notes | references/templates/ (pinout.md, bringup-record.md, test-report.md, revision-notes.md) |
| Structure checker | scripts/docs_check.py |

## What this does not prove

- That the pinout is correct (compare with the netlist).
- That the test results are real (evidence and instrument record).
- That the documentation matches the as-built board after an ECO; that is the
  ECO gate.
