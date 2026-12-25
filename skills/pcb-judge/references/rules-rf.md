# RF path rules

Applies to nets that carry RF: the antenna feed, PA output, harmonic filter
nodes, coupler, GPS feed, module RF pins. Which nets count is decided by the
project: the RF netclass plus the rf.patterns in the rules file (override with
--rules). Unconventional net names need a project pattern.
DC control/bias lines that sit in the RF netclass (`PIN_BIAS`, `RXC`,
`TR_SW`, `D15_TX`) are not judged as 50 ohm paths.

## What good looks like

1. **One width, one impedance.** The trace width comes from the stackup, not
   from habit: 50 ohm microstrip over 0.2 mm prepreg (Er 4.4) is about 0.35 mm. On a
   two-layer 1.6 mm board plain microstrip needs about 2.8 mm, so use a coplanar
   line: about 1.0 mm wide with GND 0.15 mm away and rows of vias (calculated,
   `physics-sources.md`). Changing width
   mid-run changes impedance; a taper at a pad is acceptable, a long narrow
   neck is not. A run under about 1/20 wavelength matters little.
2. **Continuous reference.** Every RF segment has ground copper directly on
   an adjacent layer, with no plane split under it. A split forces the return
   current around a loop: radiation, detuning, loss.
3. **No layer changes unless unavoidable.** Each via is an inductance and a
   stub. If a via is needed, put a ground via beside it so the return current
   changes layer with the signal. A gap beyond a quarter wavelength lets the
   structure resonate [ROSAS08, STEINBERGER22]; closer than a twentieth is a
   common rule of thumb. At 2.5 GHz in FR4 that is about 14 and 2.9 mm.
4. **No stubs.** A T on a 50 ohm line reflects: an open stub of a twentieth of a
   wavelength returns about 16 dB, a tenth about 9 dB (calculated). A matching
   stub is deliberate. Otherwise feed each load with one run or a real splitter.
5. **Antenna keepout.** No copper, no battery, no metal on any layer under
   the antenna [SWRA161]. The distance comes from the antenna or module data
   sheet; confirm the rule area covers it on all layers.
6. **Isolation.** TX and RX paths stay apart; PA output to harmonic filter is
   the shortest run; the filter sits before the connector; the coupler keeps
   its directivity geometry.

## How the script judges

Thresholds, severities and the source of each: `rule-index.md`.

- **Frequency.** R02 and R04 need the highest RF frequency. Set
  `rf.max_freq_mhz` in the rules file; without it 2500 MHz is assumed and the
  finding says so. On a VHF board that makes them far too strict.
- **R03** separates three cases: no plane beside the track (high), a power plane
  (medium; it works when it is decoupled to ground at both ends) and gaps
  (medium).
- **R06** also covers keep-outs drawn inside a footprint, such as a module's
  antenna area.
- **R07** stays quiet for a feed to a coax connector (SMA, U.FL) when no antenna
  part is on the board.
- **R08** needs a stackup with Er in the file. Each track width is judged on its
  own length and needs more than 3 mm (screening), so a short thin piece into a
  pad does not stand for the whole run. The table shows the main width. 15 %
  off 50 ohm is a return loss of about 22 dB, so it is a trigger, not a failure.

## Surrounding components (R09-R12)

The trace is only half of the RF path. R09-R12 look at what sits around it:

- **R09 connector launch:** every ground pad of the connector gets its own via
  to the plane beside the pad. A simulation of edge launches found the ground
  pads' connection to matter most, above some GHz [RIENER22].
- **R10 nearby part:** no shunt or series part near the connector is a prompt to
  ask where the ESD protection and the filter sit. Geometry does not prove the
  order.
- **R11 TX/RX isolation:** three heights above the plane leave about -20 dB of
  coupling between microstrips [LEARNEMC]. Compare that with the isolation your
  receiver needs; a plain via fence between them does not lower it
  [PONCHAK01].
- **R12 components on the path:** a series resistor (non-zero) adds loss. A
  shunt element is in series with its ground via: 0.54 nH for a 0.3 mm via
  through 1.6 mm, 8.5 ohm at 2.5 GHz [GOLDFARB91]. The check reads the value in
  the file and cannot prove the matching network.

It still does not prove: the matching network values, filter response,
coupler directivity, antenna tune, or S11. Those need the schematic values, a
field solver or a bench sweep.

## Verify against the design, not the script

- **Impedance:** compute from the actual stackup (KiCad calculator or
  Saturn), not from the default width.
- **PA drive and output:** datasheet absolute maximum. A PA module's input is often
  only tens of mW; an attenuator that is 3 dB off can destroy it.
- **Filter cutoff and harmonic rejection:** check the radio standard that applies
  to the product with a simulation or a bench sweep, not geometry.
- **Coupler directivity:** depends on trace spacing and length, not on the
  netclass.
- **Connector launch:** the connector maker's own land pattern.

## Checklist

- [ ] RF width matches the stackup-derived 50 ohm, for the whole run
- [ ] Ground on the adjacent layer under every RF segment, no split
- [ ] Every RF via has a ground via well within a quarter wavelength
- [ ] No stub, no T, no dangling branch
- [ ] Antenna keepout copper-free on every layer
- [ ] TX/RX and PA/filter order is physical, filter before connector
- [ ] RF connector launch has ground vias beside the signal pad
- [ ] TX and RX paths are separated on every layer
- [ ] Series resistors and shunt ground returns on the RF path checked
- [ ] PA input level is below the datasheet absolute maximum
- [ ] S11 and harmonics measured or simulated, not assumed
