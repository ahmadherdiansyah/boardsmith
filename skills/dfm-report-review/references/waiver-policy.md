# Waiver policy

A waiver is a recorded risk decision, not a way to silence a report.

## When a waiver is allowed

- The item is outside the fab preferred value but within the agreed IPC class
  and the drawing.
- The deviation is measured, bounded, and does not affect form/fit/function for
  this product.
- A named owner accepts the risk and the date/limits are recorded.

## When it is not

- Below the class minimum (annular ring, spacing, plating).
- Safety, high voltage, RF or reliability critical, unless the domain owner
  signs with evidence.
- The report and the drawing disagree; fix the drawing or ask the fab first.
- The item is a symptom of a design rule that will repeat on every panel.

## Record fields

| Field | Content |
|---|---|
| item id | report line |
| description | what was measured |
| standard/class | e.g. IPC-6012 class 2, clause |
| measured / required | numbers, units, method |
| decision | accept / waive / rework / ask fab |
| reason | why the decision is safe |
| owner | name |
| date | ISO date |
| scope | panel/lot/revision |

## Close-out

- Update the fabrication drawing if the waiver changes a requirement.
- Re-run the DFM report after the next design change.
- Keep the signed review with the fabrication package; the next build inherits
  the decision unless the drawing changes.
