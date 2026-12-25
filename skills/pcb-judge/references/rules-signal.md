# Signal integrity rules

Applies to clocks, SPI, SDIO, USB, UART, I2S and any net whose edge rate
matters. The script selects them by name (`USB_`, `SD_`, `SCK`, `CLK`, `SPI`)
and by the clock patterns; confirm the list against the schematic.

Crystal (C01-C03) and TVS placement (E01-E03) are in `rules-crystal-esd.md`.

For controlled-impedance interfaces, stackup/impedance tolerance, layer-change
return vias, serpentine geometry, pin-field breakout and mode conversion, read
`rules-highspeed.md` as well (sources HS/TUT/DC, with page citations).

## What good looks like

1. **Return path first.** Current returns on the plane directly under the
   trace. A layer change without a ground via nearby forces the return
   through a loop. When the new layer refers to a power plane, a ground via does
   not help: the return needs a capacitor between the two nets (G11).
2. **Three heights, not three widths.** At three times the height above the plane,
   crosstalk between microstrips is about -20 dB; it falls with
   1/(1 + (s/h)^2). The width of the track does not set it, so "3W" is
   misleading [LEARNEMC]. TI asks for 30 mil to any other signal [SPRAAR7]; the
   judge uses the smaller of the two. Crossing at 90 degrees is fine.
3. **No stubs.** A clock with a dangling branch rings. A point-to-point line is
   terminated in series at the driver [ECSS 13.11.4]; the value is the line
   impedance minus the driver's output impedance.
4. **Length matching.** TI: 50 mil (1.27 mm) within a fast pair, 150 mil (3.81 mm)
   for USB 2.0. Target impedance: USB 90 ohm, PCIe 100 ohm in TI's table (newer
   PCIe parts ask for 85), HDMI 100 ohm [SPRAAR7]. The part's own guide wins.
5. **Keep clocks away from RF and analog.** Radio modules, PAs, audio and sensor
   inputs are the usual victims; the project profile should name them.
6. **Protect at the connector.** ESD diodes right at the connector, short
   stubs, ground via next to each diode.

## How the script judges

Thresholds, severities and the source of each: `rule-index.md`.

- **G01** counts plated GND pads as return vias. TI asks for one within 200 mil
  (5.08 mm) and closer is better.
- **G03 and G08** treat nets matching `signal.stub_patterns` (USB3, PCIe, HDMI,
  MIPI, DDR, SerDes, JESD) as fast. G08 assumes the slowest common rate of that
  interface; give the real one in `signal.bit_rates`, for example
  `{"PCIE": 8.0}`.
- **G06** ignores the fan-out within 3 mm of the pair's own pads.
- **G07** gives no Zdiff where the formula does not hold; see "Not judged".
- **G09** calls a continuous supply plane an observation: ECSS accepts Vcc and
  ground planes alike [ECSS 13.12.2]. Gaps are what matter.
- **G13** names legs that differ. Asymmetry turns signal into common mode
  [CONNOR13].

## Verify against the design

- **Edge rate / frequency:** from the MCU datasheet and the bus speed.
- **Termination value:** from the driver's output impedance and the line.
- **ESD:** clamp voltage below the receiver's absolute maximum.
- **USB impedance:** 90 ohm differential from the stackup, not guessed.
- **Crystal:** load capacitance from the crystal datasheet, loop area small,
  guard ring grounded, no traces under it.

## Checklist

- [ ] Every high-speed layer change has a return via beside it, or a capacitor when the reference net changes
- [ ] No clock stub; series resistor at the source if needed
- [ ] Three heights or a 90 degree crossing from clocks to neighbours
- [ ] USB pair matched and impedance-controlled
- [ ] ESD at the connector, short stub, ground via
- [ ] Crystal loop small, load caps correct, guard ring
- [ ] Analog audio separated from switching and digital
