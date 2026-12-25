---
name: dfm-report-review
description: >-
  Review a PCB fabrication or assembly DFM report item by item: map each finding
  to the IPC class and standard, decide accept/waive/rework/ask-the-fab, and
  record the evidence. Universal: takes a DFM report, the fab capability and
  the board's IPC class; no project-specific assumptions. Use when a fab or EMS
  returns a DFM report, when asked "kenapa board ditahan", whether a waiver is
  safe, or before releasing a panel to production. It reviews; it does not edit
  the PCB or approve on its own.
argument-hint: "[dfm report + fab capability + IPC class]"
---

# DFM report review

A DFM report is a list of questions from the fab, not a verdict. Each item is
either within the agreed class, a real defect, or a capability mismatch that
needs a design or a process decision.

## Guardrails

- Read-only for the PCB. Report the required change; do not edit copper.
- Do not waive an item without a reason, a name and the IPC class it is judged
  against.
- The fab DFM is not a substitute for your own DRC/ERC; both are evidence.
- If the fab capability and the drawing disagree, stop and resolve the drawing,
  not the report wording.

## Workflow

### 1. Collect

- DFM report (CSV/PDF/portal export), fab capability sheet, fabrication drawing
  (stackup, impedance, finish, class), assembly drawing/CPL if relevant.
- The IPC class: 2 (dedicated service) or 3 (high reliability). Class 1 is rare
  for a product.

### 2. Classify each item

| Decision | When |
|---|---|
| accept | within the class and the drawing |
| waive | outside the preferred value but within the class and proven safe; record why |
| rework | design change needed (annular ring, spacing, mask web) |
| ask the fab | the report and the capability sheet disagree, or the measurement method is unclear |

### 3. Check against the standard

Use references/dfm-checklist.md. The usual items: annular ring, drill, hole to
copper, trace/space, copper to edge, solder mask web, silkscreen, via fill,
impedance, surface finish, panel/depanel, fiducials, test access, bow/twist.

### 4. Record the decision

For each item: id, description, standard/class, measured vs required, decision,
reason, owner, date. A waiver without a reason is not a waiver.

### 5. Close the loop

- Update the fabrication drawing/readme if the decision changes a requirement.
- Re-run the fab's report after a design change; do not assume it is fixed.
- Attach the signed review to the fabrication package.

## Reference map

| Topic | File |
|---|---|
| Item-by-item checklist and standards | references/dfm-checklist.md |
| Waiver policy and record fields | references/waiver-policy.md |
| Filled example | examples/dfm-review.example.md |

## What this does not prove

- That the panel will pass electrical test or assembly.
- That a waived item is harmless in every unit; it is a risk decision.
- That the fab measured what the report says; spot-check critical items.
