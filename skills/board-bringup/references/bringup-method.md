# Bring-up method

## Before power

1. Inspect under magnification: solder bridges, tombstoned passives, reversed
   polarity, missing or wrong parts, damaged connectors.
2. With the supply off, measure resistance from each rail to ground. Record it.
   A few ohms is a short; a capacitor charging on the DMM is normal.
3. Confirm the current-limit setting and the polarity of the bench leads.
4. Check that the board is not resting on metal and that the bench is ESD-safe.
5. Have the schematic, the rail budget and the test-point map open.

## Current-limited first power

- Only for rails that come from outside. A rail made on the board is enabled and measured, never fed.
- Set the supply to the rail voltage and the current limit to 1.2x the declared
  maximum (the script does this arithmetic).
- Apply power; watch the current before the voltage. A rail that jumps to the
  limit is a short or a reversed part.
- Measure at the test point, not at the supply terminals; the drop in the leads
  and the connector is part of the circuit.
- Record voltage and current for each rail, even when it passes. A table of
  PASS/FAIL without numbers cannot be reviewed later.

## Sequencing

- Follow the datasheet's power sequence; some parts require a core rail before
  I/O, or a reset released after a clock.
- Keep earlier rails on while testing the next one, unless the sequence says
  otherwise.
- If a later rail browns out an earlier one, the upstream supply or the bulk
  capacitance is undersized; fix it before boot.
- Do not hot-plug the board; power down between rewiring changes.

## Probing and instruments

- DMM for DC voltage and resistance; scope for ripple, reset, clock and
  transient response.
- Use a short ground lead on the scope; a long clip picks up more noise than
  the ripple you are measuring.
- Current: supply readout or a series ammeter; a clamp is fine for rails above
  a few hundred mA.
- Thermal: camera or thermocouple after 10 minutes at load; record ambient.

## Stage gates

| Gate | Pass criterion | Evidence |
|---|---|---|
| Pre-power | no short, correct population, polarity checked | resistance table, photo |
| Rails | every rail within tolerance, current within budget | DMM/scope table |
| Reset/clock | reset releases, clock at the right frequency and level | scope capture |
| Boot | firmware banner/version on the debug port | terminal log |
| Interfaces | each interface enumerates/links | log, photo |
| Thermal | no part above its case limit at load | thermal image, ambient |

## Failure triage

- **Rail low:** current limit tripped, short, upstream missing, feedback open,
  wrong divider, regulator disabled.
- **Rail high:** feedback open/shifted, wrong divider, regulator in bypass,
  sense line open.
- **Current high at low voltage:** short, reversed electrolytic, latch-up,
  wrong part, solder bridge.
- **Rail good, no boot:** reset, clock, boot straps, firmware image, UART pins,
  power-good delay.
- **Brownout on load step:** supply transient, bulk cap, trace/via drop,
  current limit, ground return.
- **Hot part:** current path, missing thermal pad, wrong part, short, inadequate
  copper.

## Thermal and safety

- A part at its case limit on the bench will be worse in an enclosure. Stop and
  fix the thermal path before calling the board good.
- Respect the supply and battery limits; a lithium cell can deliver far more
  current than a bench supply.
- Do not probe live mains or high-voltage rails with a handheld DMM unless the
  probe and meter are rated for it.
- ESD: wrist strap, grounded mat, and handle the board by the edges.

## Handoff

The bring-up record is part of the design history: rail table, instrument and
serial number, firmware version, ambient, failures and fixes. A board that
passes without a record is a board that will be debugged again.
