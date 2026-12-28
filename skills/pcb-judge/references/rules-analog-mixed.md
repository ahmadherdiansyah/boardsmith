# Analog and mixed-signal layout rules

Scope: op-amps, instrumentation amps, ADCs/DACs, references, sensors, audio.
RF paths are in `rules-rf.md`, digital high-speed in `rules-signal.md` and
`rules-highspeed.md`. Sources: TI "High Speed Analog Design and Application
Seminar, Section 5" (SLYP173) and Bay Area Circuits "Introduction to PCB
Design" v1.1; page numbers are PDF pages, citation key in `sources.md`.
Audio (speaker outputs, microphones, coupling capacitors, I2S) has its own
sourced rules and calculators in the audio-design skill.

## Parasitics are the design

- A trace is an inductor and a capacitor, not a wire. On 0.8 mm FR4 a 0.8 mm
  trace is about 4 nH and 0.8 pF per cm (~10 nH and 2 pF per inch) (TI p2).
  At 100 MHz that 10 nH is ~6 ohm of impedance - enough to ruin a supply pin.
- A plane pair is a capacitor: about 5 pF per cm2 (33 pF per in2) on 0.8 mm FR4
  (TI p3; the slide's "0.5 pF/cm2" is a misprint, its own formula gives 5). Useful
  above a few hundred MHz, useless at low frequency.
- A via is an inductor: ~1.2 nH for a 0.4 mm via through 1.6 mm FR4, plus
  ~0.4 pF for the clearance hole (TI p4). That is why "just one via" is not a
  connection at 100 MHz.
- Consequences: short and wide traces, multiple vias, and the return path
  directly under the signal. The TI seminar repeats this in every section.

## Return current

- High-frequency current follows the path of least impedance, which is
  directly under the trace on the reference plane (TI p6). A break in the
  plane forces a detour: loop area, radiation, ground bounce.
- At an output, the return current must close the loop through the load and
  back through the bypass capacitor ground; a single
  ground pin at the connector can cause a significant impedance mismatch (TI p7);
  use several ground points around the signal pin (TI p8).
- Every signal via needs a ground via next to it; for controlled-impedance
  vias use four ground vias around the signal via if there is room (TI p15-16).

## Bypass capacitors

- No via between the bypass capacitor and the device pin. Put the cap on the
  same layer as the IC, route the via into the cap and then into the pin
  (TI p23).
- Distance under 0.5 cm (0.2 inch); trace length-to-width ratio not more than
  3:1; wider traces and more vias are better (TI p23).
- Typical values: 100 nF general, 10 nF/1 nF for high frequency, 1-10 uF for
  low frequency, low ESR for switching supplies (BAC p24).
- Above a few MHz the capacitor's own ESL and the via inductance dominate; a
  larger cap farther away does not fix a missing local one.

## Differential analog

- Route the pair side by side, keep them together around obstacles, and make
  the lengths equal (TI p12). Kept close, both traces pick up the same noise, which
  is then common-mode and rejected; noise that enters only one trace is not
  rejected.
- Do not split the pair around a component unless the geometry is compensated;
  this is the same mode-conversion rule as in `rules-highspeed.md`.

## Stray capacitance: good and bad

- Stray capacitance is required to make a controlled-impedance line and
  harmful everywhere else: it slows signals and makes amplifiers ring or
  oscillate (TI p25).
- Above ~10 MHz, do not copy "low-speed" habits: pouring ground everywhere and
  adding guard rings can add capacitance at the wrong node (TI p24).
- Remove the ground/power plane under sensitive nodes - inverting input,
  feedback node, output up to the series resistor - unless that trace is a
  designed microstrip (TI p36-37).
- Keep the node area small: short traces, small pads, no unnecessary copper.

## Amplifier interfacing

- Isolate an amplifier from a capacitive load or cable with a series resistor at
  the output (TI p30; no value given, take it from the datasheet's plot). Between
  two active circuits 10 to 250 ohm is typical (TI p31). Place it right at the
  amplifier, not at the connector (TI p7 shows the mistake, p8 and p35 the fix).
- Terminate at the input where a transmission line is intended; 50 ohm
  microstrip on the example board (TI p35).
- Keep feedback traces short and fat; keep them on the top layer, without vias (TI p35, p37).

## Layout pattern that the TI example uses

- Signal in/out as 50 ohm microstrip; terminating resistors at the amplifier;
  output series resistor at the amplifier; 100 pF NPO bypass at the amplifier;
  bulk caps farther out with ferrite beads (TI p35).
- Solid ground plane with no spokes; ground layer directly under the signal
  layer; power plane below ground (TI p36-37).
- Multiple vias everywhere to shrink the current-loop area, including vias in
  component pads where the process allows (TI p35).
- Rounded traces, no 90 degree bends (TI p35).
- Cut-outs in planes around sensitive nodes (TI p36).

## Board-level numbers from the introductory guide

- Keep signal layers within 10 mils of the adjacent ground plane (BAC p32).
- Above 25 MHz use multiple ground planes; couple every high-frequency trace
  to a ground plane (BAC p32).
- When power and ground are on adjacent layers, recess the power plane from the
  ground-plane edge by about 150 mils to reduce edge radiation (BAC p32).
- Clock loop length as small as possible; list the clock harmonics (BAC p32) and
  compare them with the analog band.

## Thermal

- Junction temperature, not package temperature, is the limit: theta-JA =
  theta-JC + theta-CA; a PowerPAD needs the thermal pad soldered to a copper
  area with vias (TI p38-41).
- Thermal vias under a PowerPAD are part of the electrical ground, not an
  optional extra.

## What still needs simulation or bench work

Stability (phase margin with the real load), noise (nV/rtHz integrated over
the band), THD/SNR, crosstalk into the ADC, and thermal rise. Geometry checks
cannot prove any of them; say so instead of implying a pass.

## Checklist

- [ ] Every supply pin has a local bypass cap, same layer, no via in the pin path
- [ ] Cap within 0.5 cm, trace L:W <= 3:1, multiple vias to the plane
- [ ] Return current has a continuous plane under every signal; no split crossing
- [ ] Every signal via has a ground via; controlled-impedance vias have four
- [ ] Sensitive nodes have plane cut-outs and minimum area
- [ ] Differential pairs routed together and matched
- [ ] Series isolation resistor at amplifier outputs, close to the pin
- [ ] Ground plane under the signal layer, power plane below it
- [ ] Thermal pad/vias sized for the package dissipation
