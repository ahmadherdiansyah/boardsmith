# DFM, DFT, assembly and handoff rules

Scope: whether the board can be built, tested, assembled and documented - not
whether it works electrically. Sources: "The Hitchhiker's Guide to PCB Design"
(HH), Bay Area Circuits "Introduction to PCB Design" v1.1 (BAC), University of
Toronto "Guide to Designing and Fabricating PCBs" (UoT), B. Groenen "Guide to
basic PCB design using KiCAD" (KICAD). Page numbers are PDF pages; see
`sources.md`.

## DFM starts with the fab's real capability

- Do not set design rules to the supplier's minimum or maximum capability; leave
  margin (HH p65). A rule set copied from another project can be
  unmanufacturable on this one.
- Copper weight changes etch capability: a 5 mil plane clearance cannot be made
  in 2 oz copper; increase clearance with copper thickness (HH p64).
- Two things commonly stop a job at the board shop: trace width/spacing below the
  process, and a drill too large for its pad (HH p12). The judge covers the ring
  (S07, S13), drill (S08, S12), edge (S09) and thinnest track (S14). Spacing and
  hole-to-hole stay with DRC; the fab's DFM report is the authority.
- Thermal relief: a pad tied solidly to a large copper area sinks heat and can
  give a cold joint; use several spokes, usually four (BAC p28). The judge flags
  0603 and smaller parts with one buried pad (M05) and solid through-hole pins
  (M06). Solid
  is right for RF grounds, exposed pads and pins that carry real current
  (KICAD p7).
- Vias in solder pads must be filled and capped (HS p106); M09 lists open ones.
- Surface finish: HASL for general boards, ENIG for fine-pitch/flat pads; the
  finish is a fab note, not a default (BAC p30).

## Testability (DFT)

- Test points are etched targets, free of solder mask and legend ink so a probe
  makes contact (HH p48). For a bed of nails: at least 0.035 inch (0.89 mm) on the
  bottom, 0.040 inch (1.02 mm) on top, 0.050 inch (1.27 mm) preferred, and
  0.100 inch (2.54 mm) from any part on the probed side [ICT p5, p8].
- Pick one side as the DFT side and keep test points there; ICT needs access
  (HH p47-48). JTAG needs at least TCK, TMS, TDI and TDO reachable; test points
  are enough, a header is optional (HH p51-52).
- If every net gets a test point, generate them at placement time and move
  them into place; do not add them as an afterthought in copper (HH p48).

## Panelisation, fiducials, tooling

- Panelisation is a fab/assembly decision: board spacing, break-away tabs,
  tooling strips and fiducials are agreed with the supplier, not guessed
  (BAC p26-27; HH p85-86, p104-106).
- Fiducials are copper alignment marks for pick-and-place cameras. At least three
  per panel (bottom-left, bottom-right, top-left; tooling strips are fine): 1.5 mm
  round copper, mask pulled back 3 mm, 5 mm or more from the edge. JLCPCB uses
  1 mm marks, 3.85 mm from the edge. Add two local
  ones at each large fine-pitch part (BAC p27).

## Fabrication data

- Gerber RS-274X (embedded apertures) for every copper/mask/silk layer, plus
  the drill file (HH p80).
- IPC-2581 or ODB++ plus an IPC-D-356 netlist lets the fab verify artwork
  against design intent electrically (HH p80).
- The fabrication drawing carries: stackup, thickness, impedance, material,
  tolerances, mask and legend color (HH p81-91) and the revision (HH p79).
- A quote also needs finish, copper weight, layer count and smallest trace/space
  (BAC p31).
- Without notes the fab either assumes, and may build it wrong, or stops to ask
  (HH p79).

## Assembly data

- BOM: every electrical and mechanical part, including the bare PCB, hardware,
  adhesives, coatings and wire; availability and cost are checked from it
  (HH p95).
- Pick-and-place/CPL: reference, layer, X/Y, rotation; consistent with the
  footprint orientation (HH p94-96).
- Solder paste stencil artwork in Gerber, apertures 1:1 with the land; the
  assembler applies its own reductions (HH p96, p113).
- Assembly drawing: outlines, reference designators and orientation on both sides,
  hardware torque, adhesive and coating notes (HH p99-102). Mark polarity, pin 1
  and no-place parts as well; assemblers ask for them.

## Documentation checklist (what the judge should look for)

- [ ] Board revision and project name on copper/silk (M11; KICAD p11) and in the file name
- [ ] Fabrication drawing: stackup, impedance, finish, thickness, material
- [ ] Drill file and Gerber set complete; IPC-2581/ODB++ if the fab supports it
- [ ] BOM complete including mechanical parts
- [ ] CPL rotation matches footprint orientation
- [ ] Test points on one side, 1.27 mm for a fixture, mask-free (M03, M07)
- [ ] Fiducials (>= 3 per panel) and panel/tooling decided with the supplier (M04)
- [ ] Thermal relief on plane-connected pads (M05, M06)
- [ ] Open vias out of solder pads, or filled and capped in the fab notes (M09)
- [ ] Assembly notes: no-place, polarity, connectors, hardware

## Special case: milled prototypes (UoT)

The Toronto guide describes an LPKF milling workflow, not a commercial fab:
non-plated vias, 16 mil minimum routing for reliable milling, 50 mil grid,
component packages with pitch >= ~26 mil (0.65 mm) (UoT p7-10). Do not apply
those numbers to a JLCPCB/PCBWay order; use them only when the board will be
milled in-house.

## What this does not prove

- That the assembler can place every part: courtyard and clearance checks help,
  but the EMS's own DFM is the authority.
- That the test coverage is adequate: DFT strategy depends on the product.
- That the documentation is accepted by a specific fab: send the package and
  read their DFM report.
