# High-speed rules (distilled from the reference library)

Sources: Sierra Circuits "High-Speed PCB Design Guide" (2020, 115 pp), David L.
Jones "PCB Design Tutorial" Rev A (2004, 25 pp), DesignCon 2025 compiled
proceedings (1704 pp). Page numbers below are PDF pages; the full citation key
is in `sources.md`. Keys in [brackets] are
in `scripts/evidence.json`. These are published engineering rules, not measurements of
the user's board. Apply them with the board's stackup and the datasheet in hand.

## 1. Is this net high-speed at all?

- The guide's decision rule: treat an interconnect as high-speed when its length
  is at least `lambda_m / 12`, where `lambda_m = v / Fm` and `v ~ 11.8 in/ns /
  sqrt(Er_eff)` (HS p11). Example: 1 GHz on an inner layer (Er 4, 5.9 in/ns) gives lambda
  ~ 5.9 in, so any trace over ~0.5 in is a transmission line (HS p12). Outer
  layers are faster: Er_eff ~ 2.9, 6.9 in/ns.
- The frequency content is set by the edge: `Fm ~ 0.5 / tr` (HS p10; the
  same form sets the PDN bandwidth, HS p65).
- Practical trigger used by the judge: if a trace is longer than about 1/12 of
  the wavelength of the fastest edge, or the interface is a controlled-impedance
  one (USB, Ethernet, DDR, SerDes, MIPI), judge it as high-speed even when the
  clock looks slow.
- A slow clock can still have fast edges: a 100 MHz square wave carries GHz
  content, so judge the edge, not the clock rate (TUT p19).

## 2. Stackup and controlled impedance

- Four controlled-impedance structures: single-ended microstrip, single-ended
  stripline, microstrip differential pair, stripline differential pair (HS p28-29).
  The variables that set Z0 are H (dielectric height), W, T, Er, and S for a pair.
  The formulas, their limits and their sources are in `physics-sources.md`. The
  judge computes only where they hold and labels the result an estimate.
- Impedance tolerance: +/-10 percent is typical; +/-5 percent is what Sierra
  itself offers (HS p30). Its calculator claims +/-2 percent on impedance
  (HS p44). Ask the fab which tolerance it signs up to.
- Mark controlled-impedance nets in the schematic: differential pairs as 85/90/
  100 ohm, single-ended as 40/50/55/60/75 ohm, with N/P suffixes (HS p31).
- Route controlled-impedance traces over solid reference planes; for stripline
  put ground or unbroken power above and below the pair (HS p40-41, p84).
- Signal layers should be separated by ground or continuous power planes; when
  that is impossible, control the coupling (HS p47).
- FR4 is comfortable below ~2.5-3 GHz; above 5 GHz its Dk falls (about 4.7
  towards 4) (HS p48). Low-loss laminates are grouped by frequency on HS p50-51. Dk changing with frequency means different spectral components
  arrive at different times - distortion, not just loss (HS p48).
- Glass weave: tight weave = more uniform Dk and thickness; loose weave = Dk
  variation across the board (HS p54), seen as impedance variation along a pair
  (HS p56). E-glass Dk ~6.5 / Df ~0.006 at 5 GHz; Si glass ~4.5 / 0.004
  (HS p55). DesignCon 2025 adds a quantitative weave model: skew is generated
  mainly in the straight sections, curved sections contribute little, so weave orientation matters most on long straight runs (DC p1522-1545).
  It is irrelevant below about 5 Gbps.
- Manufacturing limits tied to the stackup: prepreg layers under 10 mil, at most
  three prepreg types; avoid low-resin/high-glass prepregs such as
  7628 and 2116, which risk resin starvation (HS p41, p57). Aspect ratio ~1:10 for
  through-hole, ~1:0.75 for microvias; at most ~3 lamination cycles; use
  backdrilling instead of many blind vias to save cycles (HS p46). For 3 mil lines the
  starting copper is about 9 um (HS p46).
- Board thickness: most products sit near 62 mil (1.6 mm); keep the stackup
  symmetrical (HS p45).

## 3. Routing rules that survive review

- Bends: minimise them; when needed use 135 degree (two 45 degree) bends, not
  90 degree (HS p87). A right angle is mostly a matter of style (no measurable
  EMI, TUT p11). Acute angles are not reported: no process data was found for the
  "acid trap" they are blamed for.
- Serpentine (length tuning) geometry: keep at least 4x the trace
  width between adjacent copper of the same net, and make each bend segment
  longer than 1.5x the trace width (HS p87). Coupling between the folds shortens
  the delay [WU95]. DRC skips this because it is one net; the judge measures the
  gap against three heights above the plane (G14).
- Spacing: increase it wherever routing allows; the energy falls with the square
  of distance. Tight coupling to the reference plane decouples the trace from
  its neighbours (HS p20). Three heights above the plane give about -20 dB
  between microstrips; the track width does not set it [LEARNEMC].
- Orthogonal routing: run aggressor and victim on different layers at right
  angles where possible, and shorten parallel runs (HS p20).
- No traces over a plane split or void. If crossing is unavoidable, use stitching
  capacitors across the split to provide a return path (HS p40); otherwise the
  return current loops and radiates. If both sides are ground, a copper bridge
  under the trace is better than a capacitor (HS p37).
- Plane margin: TI keeps high-speed pairs 90 mil (2.29 mm) inside the plane edge
  [SPRAAR7] (judge rule G12); HS p36 asks for 3 trace widths.
- Reference plane: outer layers are fine for high-speed signals when the
  adjacent layer is a complete ground; without it the impedance is high and
  undefined (HS p40).
- Layer change: put a ground return via beside the signal via (HS p38, p98; pairs
  p32, p90; judge rule G01). That only works when both layers refer to ground. If
  the new reference is a power plane, the return needs a 10 to 100 nF capacitor
  between the two nets beside the via (HS p37, p98-99; judge rule G11).
- Stubs: avoid them; pull-up/pull-down resistors on high-speed nets are common
  stub sources - use daisy-chain routing (HS p88). A stub a quarter wavelength
  long resonates and attenuates the signal at that frequency (HS p16, p21).
- Length matching: compensate each segment individually, not just the total;
  DRC only sees total length. Prefer routing matched signals on the same layer
  because propagation speed differs by layer (HS p93). Measured 9 in coupons
  showed no difference between per-segment and total matching (DC p728-735), so
  treat per-segment matching as good practice, not as a defect. Watch CAD length
  bookkeeping: pad entry and via length may or may not be counted - make pad
  entry symmetric (HS p94).
- Differential pairs: keep the pair symmetrical and its spacing constant except at
  the pads (ECSS 13.11.3; G06). The spacing itself follows from the impedance.
  Both legs need the same layers and
  the same number of vias, side by side (HS p90-91; judge rule G13). Match to a fraction of the rise
  time (the guide quotes 20 percent of tr, HS p41). For PCIe 6.0, Intel shows
  physical length matching is not enough: electrical delay compensation improved EIPS by ~2 ps and eye height by 0.8 mV for a 37 mil source
  skew (DC p715-736).
- Mode conversion: asymmetry turns differential into common mode. Avoid
  serpentines in the main run; put length correction where the geometry is
  already disrupted, near the BGA or connector; keep both lines as symmetric as
  possible; simulate with a full 3D solver for critical lanes (DC p798-822).
- Pin-field breakout: manufacturing mis-registration exposes trace edges to
  antipads and degrades crosstalk. Keep breakout traces 3-4 mil off the
  antipad edge and short (DC p760-773). Antipad size is a trade: a smaller one
  cuts crosstalk but lowers the via impedance (DC p766-768, p831-832). For a 224G
  BGA the pin-map pattern, not the via shape, gave ICN 0.89 mV and 80 GHz
  (DC p1428, p1432).

## 4. Vias, stubs and backdrilling

- A via stub is a resonant circuit; energy at its resonance is absorbed
  (HS p21). Backdrilling removes the unused barrel (HS p106).
- Quarter-wave resonance of a stub: f_res = c / (4 * L_stub * sqrt(Er)). A 1.5 mm
  stub in Er 4.4 computes to 24 GHz, a 5 mm stub to 7 GHz; measured ones sat at 0.70
  to 0.75 of that on two thick, many-layer boards. G08 uses Polar's limit instead:
  stub in mil below 300 divided by the rate in Gb/s [AP8204].
- Via voids in planes create current-density hot spots; place vias about 15 mil
  apart when possible so the plane can pass between them (HS p86).
- Via current: rate the barrel as a track of the same cross section (ECSS 13.6.3;
  judge rule P08): about 1.0, 1.2, 1.4 and 1.6 A at 10 C rise for 0.2, 0.3, 0.4 and
  0.5 mm holes with 18 um plating. The table in HS p109 follows the older
  IPC-2221 chart and is not used. Parallel vias do not share evenly: in a 190-via
  field the worst one carried about 1.7x the average (DC p982-988). More than
  about 14 vias on one pad gained little (DC p1128-1138); the neck feeding them
  became the hot spot.
- Drill/pad by class for an 8 mil drill (HS p108): class 2 needs an 18 mil pad at
  1/2 oz and 20 mil at 1 oz; class 3 needs 21 mil (1/2 oz, up to 8 layers) or
  23 mil (1 oz, or more layers). Heavier copper needs a wider ring.
- Aspect ratio: 8:1 is a normal process and 10:1 a hard one (PCBWay; HS p46, p108;
  judge rule S12).
- Via in pad: fill and cap it unless it sits in a thermal pad (HS p106-107; judge
  rule M09). An exposed pad needs its own vias to the plane (HS p107; P09).
- Microvias are <6 mil; smaller vias have less capacitance, short large-diameter
  vias have less inductance; keep high-transient power planes adjacent to
  ground to cut loop inductance (HS p110).
- Ground stitching: connect top and bottom ground with many vias; on a
  two-layer board keep one full ground area under the most sensitive section
  (HS p85; TUT p19).

## 5. Power distribution (what the layout can and cannot fix)

- PDN noise: V = L * dI/dt; the loop inductance of the power/ground path times
  the load step sets the noise (HS p63).
- Target impedance: Ztarget = (Vcc x ripple) / (0.5 x Imax), from DC up to
  fm ~ 0.5/tr (HS p65). Example: 3.3 V, 3 percent, 3 A gives 0.066 ohm (HS p66).
  The 0.5 assumes the load step is half of Imax; use the real step if you know it. Pick decoupling so the impedance stays under it across
  the band, not just at one frequency.
- Real capacitors are RLC: above self-resonance they look inductive; paralleling
  two values creates an anti-resonance peak between them (HS p68). That peak is
  why "more caps" can make PDN worse if placement and values are chosen by
  habit.
- Plane pair capacitance: C(pF) = 225 * Er * A / h (A in in^2, h in mil, HS p74).
  Example: 24 in^2 at 4 mil and Er 3.8 gives 5130 pF and a plane resonance near
  160 MHz (HS p75). Useful in the 100-200 MHz band; not a substitute for
  decoupling.
- Placement: local decoupling close to the pin with wide traces, its own vias on
  both pads and a thin dielectric to the plane (HS p72, p74, p84).
- Mounting decides what the capacitor is worth. Measured on a 4-layer board:
  0.12 nH with best practice, 2.35 nH with 0.5 cm of narrow trace in the ground
  return, 8.5 nH about 2 cm away (DC p1069). That is 4 to 5 nH per cm of narrow
  trace, on either pad.
- PGND vias are thermal copper too: in a DDR5 PMIC study, increasing PGND vias
  from 4 to 14 to 30 lowered PMIC temperature, with the gap widening at higher
  load; the effect is DCR/copper, not just "thermal vias" (DC p1122-1142).
- In-situ PDN measurement from the die outward is possible and reveals
  the on-die capacitance and package resonance ("Bandini mountain") that a
  board-level measurement at the supply pins does not show (DC p1073-1074). Do not
  claim PDN margin from board-level data alone.

## 6. Materials, loss and temperature

- Loss has two parts: conductor (skin effect) and dielectric (Df). Both rise with
  frequency (HS p21, p48). Roughness adds to conductor loss, but how much is
  disputed (next points).
- Use Dk/Df measured at the operating frequency; for impedance, out-of-plane Dk
  is the significant one (DC p346-368).
- The Cannonball-Huray roughness model applies to HVLP copper in the 70-100 GHz
  range (DC p346-368). In one study smooth and
  mechanically roughened wire lost the same, about twice the smooth-copper theory
  (DC p1452-1453; PTFE stripline, usable to ~6 GHz). Another shows loss at 50 GHz
  rising with roughness (DC p292-293). Do not quote a roughness penalty as fact.
- Copper crystal structure and annealing changed insertion loss only slightly
  at matched roughness (DC p369-389).
- Temperature: at 53 GHz a 224G line lost an extra 0.066, 0.136, 0.192 and
  0.237 dB/in at 60, 90, 120 and 150 C against 30 C (DC p343), about 20 to 25
  percent at the top end. Measured skew moved by less than 1.1 ps over 8 in
  (DC p341).
- Above ~80 GHz, radiation and reflection from PCB resonances become brick
  walls for conventional topologies (DC p1331-1355).
- As-designed and fabricated S-parameters differ: in one build the inner-layer
  roughness was twice the assumed value and prepreg Dk was 3.29 instead of 2.94
  (DC p1404). The usual answer is 5 to 10 dB of simulation margin; the paper's
  point is to shrink it by calibrating the model on a test board (DC p1391,
  p1411).

## 7. EMC and manufacturing interplay

- Keep power and ground tracks close together; do not send them in opposite
  directions around the board (TUT p12).
- Ground: use a lot of copper, dedicate one plane to ground on multilayer
  boards, put it closest to the top layer, and use star routing from the main
  filter capacitor for critical sections (TUT p19).
- Split planes only when there is a real need (for example ESD/chassis
  isolation); any trace crossing the split must cross at the single connecting
  point, otherwise the return loop radiates (HS p85-86). The "virtual split"
  approach keeps one copper plane and an imaginary boundary that neither digital nor analog traces
  cross (HS p101).
- Place surge suppressors at the incoming connector, with no via in the
  suppressor-to-connector path (HS p83).
- Clearance by voltage: use the table and its conditions in `physics-sources.md`
  (TUT p8-9). It is a sanity floor for non-mains circuits; the product standard and
  the fab's DFM rule win.
- Minimise the number of drill sizes; every extra size adds tooling cost
  (TUT p13).

## 8. How this maps onto the judge

| Rule family | Source-backed check | Still needs simulation/bench |
|---|---|---|
| R01-R12 | width, Z0, reference plane, stitching, stubs, antenna, launch | S11, harmonics, isolation, coupler directivity |
| G01-G14 | return via and reference change, skew, pair gap and symmetry, plane margin, serpentine gap, parallel runs | eye/BER, mode conversion, COM |
| P01-P10 | track and via ampacity, decoupling distance, plane coverage, feedback routing | PDN impedance, target impedance, thermal |
| S01-S14 | stackup, annular ring, aspect ratio, drill, edge, parked parts | fab capability, assembly |
| M01-M11 | silk, courtyards, via in pad, thermal relief, test points | pick-and-place, soldering |

When a finding depends on a number in this file, quote the source and page so the
user can check it. When the question is beyond geometry - impedance, loss,
crosstalk in dB, PDN - say that it needs a solver or a measurement and name the
instrument.

## 9. Review checklist (high-speed)

- [ ] Every interface classified as high-speed or not (lambda/12, edges)
- [ ] Controlled-impedance nets marked, stackup and tolerance agreed with the fab
- [ ] Reference plane continuous under every high-speed run; no split crossings
- [ ] Layer changes have return vias, or a capacitor when the reference net changes
- [ ] 135 degree bends, serpentine gap >= 3 heights, segments > 1.5W
- [ ] Pair symmetry (layers, vias), constant gap set by the impedance, matched on one layer
- [ ] Pin-field breakout short, traces 3-4 mil away from antipad edges
- [ ] PDN target impedance computed; decap placement and anti-resonance checked
- [ ] Loss budget includes temperature and as-fabricated Dk and roughness
- [ ] EMC: connector protection at the entry, no split-plane crossing, no dead copper
