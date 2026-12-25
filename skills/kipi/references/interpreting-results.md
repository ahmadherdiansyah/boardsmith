# Reading KiPI results

KiPI answers three questions: does the copper deliver the voltage (DC), does
the PDN stay quiet over frequency (AC), and how much noise couples between
nets. The numbers are simulation; the pass/fail thresholds are yours (or the
datasheet's).

## DC

| Result | What it is | How to judge |
|---|---|---|
| IR drop | voltage lost in copper between source and load | compare with the load voltage window (tol_min/tol_max); the GUI's PASS/FAIL uses exactly that |
| Voltage map | absolute voltage per node/rail | at the load pins, not at the source |
| Current density (A/mm2) | local copper current per area | convert to temperature rise with IPC-2152 (ECSS D.2 fit in pcb-judge physics-sources.md); do not use a made-up universal A/mm2 limit |
| Power density (W/mm2) | local loss per area | hot-spot finder; correlate with the thermal map when enabled |
| Via current | current through each plated hole | compare with via_current_limit_a (default 1.0 A) and the fab's plating; a chain of vias shares current |
| Temperature (thermal on) | electro-thermal solution | max_temp_c / max_rise_c in the thermal block; model assumptions dominate |

Rules of thumb, clearly labelled as such: many digital rails budget 3-5 % of
the rail for DC+AC combined, analog/RF rails 1-3 %. Use the actual load
datasheet and the design budget; a PASS at the tolerance edge is not margin.

Current density and temperature are coupled: the same A/mm2 means different
temperature rise on 1 oz vs 2 oz copper, with or without planes. If thermal is
off, the current-density map is only a bottleneck finder.

## AC (PDN impedance)

- The target impedance method: choose Ztarget = allowed ripple / load step,
  then require |Z| below it across the band (the KiPI target-impedance
  calculator implements this; the method is Larry Smith's).
- |Z| is dominated by the capacitor network's ESL/ESR and the plane/via
  inductance, not by the nominal capacitance at high frequency. Look for
  anti-resonance peaks between capacitor groups, not just the low-frequency
  level.
- KiPI's AC settings matter: dc_bias, mfg_tolerance, aging and temperature
  change the effective capacitance. If they are off, say so.
- A simulated |Z| curve is not a measurement. In-situ PDN measurement from the
  die outward (DesignCon 2025 p1052) is the bench counterpart; a VNA on a
  coupon is the other.

## Coupled noise

- The noise result is only as good as the aggressor model: edge rate, drive,
  dead time, victims and the scan preset. Record them with the number.
- Compare the victim peak with its noise margin or input threshold; an
  absolute mV number without a receiver limit is not a verdict.
- Scan mode ranks victims around the aggressor; it is a screening tool, not a
  full crosstalk budget.

## Evidence levels

| Claim | Evidence |
|---|---|
| "IR drop is X mV at the load" | KiPI DC solve with the stated copper/via/stackup inputs |
| "this trace is 8 A/mm2" | KiPI current-density map; temperature still needs IPC-2152/thermal |
| "PDN is below target" | KiPI AC sweep with the stated capacitor models and settings |
| "board passes" | none of the above alone; the design budget and bench/fab sign-off own that |

## Heat

- Split of heat between pins, laminate conduction, still air and no enclosure are all
  assumptions. State them with the number. A changed laminate name moved one result by 6 C.
- theta in `--theta` is junction to the board at the pins, not theta_JA; theta_JA already
  contains a test board and would count it twice.

## Escalate to bench or a solver when

- A marginal PASS depends on capacitor ESR/ESL, DC bias or aging that KiPI
  modelled from nominal values.
- The AC result is near the target at a resonance peak.
- Thermal is on and the temperature is near a package or material limit.
- The coupled-noise victim peak is near its threshold.
- ODB++/HyperLynx input omitted copper features that the KiCad extract keeps.

## Handoff checklist

- [ ] KiPI version, board revision, snapshot/source (KiCad, ODB++, Hyp)
- [ ] Nets selected, VRM/load/link list with currents and tolerances
- [ ] Stackup, via plating, zone-fill state, thermal settings
- [ ] DC: worst IR drop and its load; PASS/FAIL and margin
- [ ] AC: |Z| vs target, worst resonance; capacitor model assumptions
- [ ] Noise: aggressor/victim settings and peak
- [ ] What is simulation, what is datasheet, what still needs measurement
