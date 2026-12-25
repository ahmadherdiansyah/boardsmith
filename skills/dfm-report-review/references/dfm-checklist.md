# DFM checklist and standards

Judge against the agreed IPC class (IPC-6012/IPC-A-600 class 2 or 3) and the
fabrication drawing. The "check" column is what to compare, not a universal
number.

| Item | Standard / reference | Check | Typical decision |
|---|---|---|---|
| Annular ring | IPC-6012, IPC-A-600, IPC-2221/2222 | measured ring vs class minimum and drill | rework if below class; waive only with evidence |
| Drill size/tolerance | IPC-6012, fab capability | finished hole vs drawing and lead | ask fab if capability mismatch |
| Hole to copper | IPC-2221/2222, IPC-6012 | clearance from hole edge to copper | rework if below |
| Trace width/space | IPC-6012, IPC-2221/2222 | measured vs drawing/class | rework or ask fab |
| Copper to board edge | IPC-2221/2222, fab capability | distance vs drawing | rework if exposed |
| Solder mask web/sliver | IPC-A-600, IPC-6012 | mask web width, sliver, bridging | ask fab/rework |
| Silkscreen | IPC-A-600, assembly drawing | over pads, legibility, min line | accept/waive |
| Via protection | IPC-4761 (types I-VII) | tented/plugged/filled vs drawing | rework if type wrong |
| Impedance | IPC-2141A, fabrication drawing | coupon result vs target/tolerance | ask fab/rework |
| Surface finish | drawing, IPC-4552 for ENIG | finish type/thickness vs drawing | ask fab |
| Board thickness | drawing, IPC-6012 | measured vs drawing tolerance | ask fab |
| Bow/twist | IPC-6012 class limits | measured vs class | ask fab |
| Panel/depanel | IPC-2221/2222, assembly drawing | rail, tab, tooling, fiducial | rework/waive |
| Fiducials | assembly drawing, IPC-A-610 context | count, side, contrast, clearance | rework |
| Test access | IPC-9252A (bare board), test plan | probes vs test points | ask fab/EMS |
| Assembly clearance | IPC-A-610, courtyard | part spacing, height, access | rework |

## How to read a finding

1. What is measured, on which layer/panel, with what method?
2. What is the required value: class limit, drawing, or fab capability?
3. Is the difference a defect, a capability limit, or a preference?
4. Can the design change without a new revision? If not, it is a new ECO.

## Class 2 vs class 3

Class 3 tightens annular ring, plating, mask and inspection. A board designed
for class 2 cannot be "upgraded" by asking the fab; the design and drawing must
state class 3 and the fab must be qualified for it.

## Common false alarms

- A measured value below the fab's preferred but within the class.
- A silkscreen over a mask-covered trace (not a pad).
- A via type the drawing intentionally specifies (IPC-4761).
- A panel feature that the assembly drawing, not the board, controls.
