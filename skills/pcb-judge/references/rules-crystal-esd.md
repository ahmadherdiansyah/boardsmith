# Crystal and ESD layout rules

Scope: quartz/ceramic resonators and their load network; ESD protection at
user-accessible connectors. Sources: ST AN2867 Rev 25 (oscillator design guide,
PDF pages), Microchip DS70005591D section 2.7, TI SLVA680A (ESD layout guide) and
Meiguni et al., IEEE Trans. EMC 2021. Links and DOIs: `scripts/evidence.json`.

## Crystal oscillator (AN2867 section 7, pp. 45-50)

- Mount the crystal as close as possible to the MCU oscillator pins. Long
  paths add stray capacitance and pick up noise; both shift the frequency and
  slow startup (AN2867 p45). ST gives no number. Microchip asks for at most half
  an inch (12 mm) between the main oscillator circuit and its pins.
- Keep the two load capacitors CL1/CL2 next to the crystal and symmetric. The
  load capacitance is CL = (CL1*CL2)/(CL1+CL2) + Cs, where Cs is PCB stray
  capacitance; asymmetry changes the effective load on each side (AN2867
  p12-13).
- Surround the oscillator with a ground guard ring tied to the ground plane,
  and keep a local ground plane under it (AN2867 p46-49).
- Keep other signals and their return currents away from the crystal area; no
  foreign copper and no extra test points inside the guard (AN2867 p48-50).
- The gain margin must be at least 5: gm >= 5 * gmcrit, with
  gmcrit = 4 * ESR * (2*pi*F)^2 * (C0 + CL)^2 (AN2867 section 3.4). Check it
  from the crystal datasheet and the MCU's gm.
- For the LSE (32.768 kHz) the guide recommends conformal coating over the
  crystal, CL1/CL2 and the OSC_IN/OSC_OUT paths against moisture and dust
  (AN2867 p46, p49).

Judge mapping: C01 crystal more than 12 mm from the MCU pin; C02 load capacitor
more than 5 mm away (a screening value) or absent, info because some chips have
them inside; C03 foreign copper under the crystal. Confirm part types against
the BOM.

## ESD protection (TI SLVA680A)

- Put the TVS at the connector, and the protected chip much farther from the TVS
  than the TVS is from the connector (section 2.1). The trace to the chip is then
  the larger inductance and the current takes the TVS. Measured and simulated
  residual currents agree [MEIGUNI21].
- Return the TVS to the connector's ground with a short, wide path; a long or
  thin return adds inductance and raises the clamping voltage.
- Avoid a via in the shunt path between connector, TVS and ground; each via is
  inductance that raises the clamping voltage.
- Protect every user-accessible I/O (USB, charger, audio, antenna connectors
  that a person can touch); internal board-to-board headers may not need it.
- Check polarity and working voltage against the rail: a unidirectional TVS
  with the cathode on the rail, a bidirectional part for AC or unknown
  polarity. The project's own polarity contract (if any) owns that check.

Judge mapping: E01 the TVS is nearer to the chip than to the connector; E02 no ESD
device found on a connector (a question: the file cannot tell which connectors a
person can touch); E03 the nearest ESD device is on the other side of the board,
so the surge path needs a via. If no chip sits on the protected net itself, for
example behind a series resistor, E01 stands under "Not judged".

IEC 61000-4-2 defines the test levels and the test. It is not a layout source.

## What still needs the bench

- IEC 61000-4-2 contact/air discharge, pre-compliance scan, and the product's
  own ESD test plan.
- Crystal startup, frequency pulling and negative-resistance margin over
  temperature; AN2867's gmcrit calculation is a paper check, not a measurement.
- Crosstalk/EMI into the oscillator, which needs a near-field probe or a
  spectrum scan.

## Checklist

- [ ] Crystal within a few mm of the MCU, short OSC_IN/OSC_OUT
- [ ] CL1/CL2 close and symmetric; CL matches the crystal datasheet
- [ ] Ground guard ring and local ground plane; no foreign copper
- [ ] gm margin >= 5 (AN2867 3.4) from datasheet values
- [ ] TVS at each user-accessible connector, short wide ground return
- [ ] No via in the TVS shunt path; polarity/working voltage correct
- [ ] ESD and crystal behaviour measured, not only checked on paper
