# Documentation standards and principles

## Standards

| Source | Covers | Evidence level |
|---|---|---|
| IEEE 315-1975 | graphic symbols for electrical/electronic diagrams | standard |
| IEC 61082-1 | preparation of documents used in electrotechnology | standard |
| ISO 7200:2004 | data fields in title blocks | standard |
| IPC-2615 | printed board dimensions and tolerances | standard |
| IPC-2221B / IPC-2222B | design documentation, fabrication drawing content | standard |
| IPC-A-610 | assembly acceptability and assembly drawing context | standard |
| IPC-6012 / IPC-A-600 | fabrication class and acceptability (referenced by the drawing) | standard |

These define how drawings and title blocks are made, not what your product
needs. The document set and the acceptance limits are a project decision.

## Principles

- Single source of truth: netlist/design data, BOM and measured results. A
  document that copies another document drifts.
- Traceability: revision, date, author, approval and the ECO that produced it.
- Evidence: measurements have an instrument, a condition and a result; a
  PASS with no number is not evidence.
- Audience: a fab drawing is not an assembly drawing; a pinout is not a
  schematic.
- Machine-readable where possible: Markdown/CSV tables can be checked; a
  screenshot cannot.

## Title block

Use ISO 7200 fields: title, document number, revision, date, author, approver,
sheet, scale. The project may add company/project identifiers, but do not
remove the revision/date/approval fields.

## Pinout

- One row per connector pin: connector, pin, net, function, voltage/domain,
  direction, notes.
- Generate from the netlist/design data.
- Mark power, ground, no-connect and reserved pins explicitly.
- Cross-reference the schematic sheet.

## Fab and assembly drawings

- Stackup, impedance, finish, class, tolerances, board thickness, material.
- Assembly: CPL, polarity, no-place, hardware, torque, stencil.
- The fab/EMS reads these, not the chat. Put the requirements in the drawing.

## Records

- Bring-up record: rail, expected, measured, instrument, ambient, result, who.
- Test report: test, limit, result, evidence, date, firmware version.
- Revision history: rev, date, change, ECO id, approval, affected documents.
- Errata: issue, impact, workaround, fixed-in revision.

## Review

A second person compares the document with the source and signs. The checker can
prove a section exists; only a reviewer can prove it is true.
