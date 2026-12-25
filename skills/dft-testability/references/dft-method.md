# DFT method and sources

## Standards and what they cover

| Source | Covers | Evidence level |
|---|---|---|
| IPC-9252A, Requirements for Electrical Testing of Unpopulated Printed Boards | bare-board continuity/isolation test, test data | standard |
| IEEE 1149.1-2013, Test Access Port and Boundary-Scan Architecture | JTAG chain, TAP, boundary scan | standard |
| IEEE 1149.6-2015, Boundary-Scan Testing of Advanced Digital Networks | AC-coupled/differential boundary scan | standard |
| IPC-2221B / IPC-2222B | design of pads, clearance, test features (general design) | standard |
| IPC-A-610 | assembly acceptability and access | standard |
| IPC-7351B | land patterns (pad geometry, not test strategy) | standard |

The 0.9 mm (35 mil) test-pad size, one-side probing and mask-free pads are
industry practice from ICT/fixture vendors, not a single standard clause.
Confirm with the EMS.

## Strategies

### ICT / bed-of-nails

- A fixture with spring probes contacts pads/vias on one side.
- Needs tooling holes, probe keepout, and a test-point list with net names.
- High volume, fast per board, fixture cost and lead time.
- Probe pressure and board support matter; thin boards need support.

### Flying probe

- Two or four moving probes contact pads/vias, often both sides.
- No fixture; slower per board; good for prototypes and low volume.
- Needs accessible pads, not necessarily one side.

### Boundary scan (JTAG)

- Uses the IEEE 1149.1 TAP: TCK, TMS, TDI, TDO, optional TRST.
- Tests interconnect between JTAG parts without physical probes.
- Needs the chain wired and a header or pads; check the part datasheets.
- IEEE 1149.6 extends this to AC-coupled differential links.

### Bare-board test

- The fab tests the unpopulated board for opens/shorts against the netlist
  (IPC-9252A). This is not a functional test; it catches fabrication defects.

## Test-point rules of practice

- One side where possible; keep the probe field clear of tall parts.
- Dedicated pad or via, not a fine-pitch component lead.
- Mask-free and legend-free contact area.
- Enough pad for the probe (commonly 0.9 mm/35 mil or larger; confirm).
- Distributed ground points for probing and for the fixture.
- Label on silkscreen or assembly drawing; keep the net list in the test file.
- Do not put test points under shields, displays or connectors.

## Coverage

A functional checklist is stronger than a percentage:

- Every power rail: access, expected voltage, current limit.
- Reset, boot straps, programming/debug header.
- Clocks and reference oscillators.
- Key interfaces: USB, UART, SD, radio control/data.
- Safety/protection: charger, fuel gauge, protection FETs.
- Spare GPIO for bring-up.

For each, record the access point, the expected value/signal and the pass
criterion. A board can have 90 percent net coverage and still miss the one rail
that matters.

## Panel and fixture

- Panel test needs rails, tooling holes and fiducials consistent with the
  fixture.
- Break-away tabs and edge clearance can block probes; check the panel drawing.
- The fixture house needs the test-point coordinates and the net list, not just
  a PDF.

## Evidence and limits

Standards define test data and boundary scan; they do not define the coverage
your product needs. That is a design decision, recorded with the test plan.
