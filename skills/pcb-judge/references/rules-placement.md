# Placement rules (PL02-PL05)

These checks measure the user's placement. They never move a part. Placement
is a design decision, so most of these are informational or heuristic; only
the rule-area keepout is a direct declaration by the board.

## Connectors and the board edge

No rule: no source gives a distance, and board-to-board connectors belong in the
middle. The report's `placement.connector_edge_distance_mm` lists how far each J*
part sits from the edge. Compare it with the enclosure and ask.

## PL02 - fast net spans a large part of the board

- Severity: info. Confidence: measured.
- Rule: a net matching the high-speed or stub patterns whose pads span more than
  placement.net_span_ratio (default 0.6) of the board diagonal.
- Why: high-speed parts belong together and their traces should be short (ECSS
  13.12.2h-i). The ratio is a screening value without a source.
- Not a defect: a deliberate run to a connector can be correct.

## PL03 - hot and temperature-sensitive parts close

- Severity: medium when you gave the hot part's temperature, else info.
- Rule: a placement.hot_refs part is closer to a placement.sensitive_refs part
  than 7.62 mm (source at 40 C), 15.24 mm (60 C, also assumed when no temperature
  is given) or 38.1 mm (hotter).
- Requires both lists in the project rules; with empty lists the check is
  skipped. Fill them from the data sheets.
- Source: TI SNOAA01 table 1, for a temperature sensor at 20 C ambient. Other
  sensitive parts tolerate more; their data sheet is the real limit. An isolation
  slot shortens the distance (same note).

## PL04 - footprint inside a keepout that forbids footprints

- Severity: high. Confidence: measured.
- Rule: a footprint origin lies inside a rule area whose
  DoNotAllowFootprints flag is set, on a layer the footprint uses.
- Why: the board itself declares this area closed to parts (for example an
  antenna keepout). This is not a heuristic.
- The judge only reports; the user owns the move.
- Source: the rule area's own flags in the KiCad board.

## PL05 - test point covered by, or close to, another part

- Severity: low when another footprint's box covers the pad, info when a part is
  within 2.54 mm. Confidence: inferred and measured.
- Why: test points stay clear of parts (ECSS 14.3.3g-h); a bed-of-nails fixture
  wants 0.100 inch around the probe [ICT p5]. Hand probing does not.
- The box overstates the real body; look in 3D before calling it blocked.

## Configuration

~~~json
"placement": {
  "net_span_ratio": 0.6,
  "hot_refs": {"U5": 80, "Q2": 60},
  "sensitive_refs": ["U9"]
}
~~~

Put project values in the project rules file (see .pcb-judge/profile.md); the
skill defaults are generic and leave PL03 off. `hot_refs` may also be a plain list;
60 C is then assumed.

## What is not checked

- Connector orientation or opening direction.
- Component height, 3D clearance, enclosure or display stack (use
  mechanical-fit).
- Thermal rise or airflow (use thermal-design).
- Part orientation, pin-1 direction or polarity.
- Whether a functional block is placed as intended; PL02 only measures span.
- Assembly sequence, service access or cable routing.
- Placement against the schematic grouping; the judge has no schematic view.

## Reviewing a placement finding

1. Is the part actually on the board (not parked outside the outline)?
2. Does the project profile declare this part as hot?
3. Is the span/keepout/overlap intentional and documented?
4. If a move is needed, write it as a handoff; never move it yourself.
