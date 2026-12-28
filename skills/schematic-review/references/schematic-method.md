# Schematic review: rules, formulas and sources

`[KEY pN]` points to the sources table at the end. **Principle** means that the
sources give the reason but no number. The severities are this skill's own; no
standard assigns them.

## Why a second check after ERC

- An electrical rule check sees pin types and open pins. It does not know what
  the datasheet asks for around a pin.
- In a small study, four of seven participants with some circuit training left
  at least one error in a schematic. All four had a power error, most often the
  wrong regulator voltage; two also joined the wrong interface pins
  [TYPEDSCH p12]. Seven people cannot give an error rate. They do show where to
  look first: supplies, then pin pairs. This is a preprint.

## Rules of sch_review.py

| Rule | Speaks when | Basis |
|---|---|---|
| SC01 | an enable, reset, shutdown, mute or boot pin of a chip is open | A floating CMOS input drifts to its threshold; current rises and outputs may oscillate [SCBA004 p3-5] |
| SC02 | such a pin is driven only by another chip, with no resistor | While the driver is high-impedance the input has no defined level [SCBA004 p4]; a pull-up or pull-down defines it, usually 1 to 10 kohm [SCBA004 p5] |
| SC03 | a MOSFET gate has no resistor to its source or to a rail | The gate floats until the driver works, and a rising supply can turn the MOSFET on [SLUA618 p21] |
| SC04 | SDA or SCL has no pull-up, or the resistors in parallel are too small | Both lines are open-drain [UM10204 p8]; window from [SLVA689 p3] and [UM10204 p43-44, p50] |
| SC05 | CC1 or CC2 of a USB-C socket has no 5.1 kohm to ground, or both share one | A device must show Rd on both pins, 5.1 kohm within 20 %, or 10 % to read the current level [AN5225 p10]; a cable with a chip loads the other pin with Ra [AN5225 p8] |
| SC06 | more than 10 uF sits on VBUS, counted through diodes, ferrites, fuses and coils | Above 44 ohm in parallel with 10 uF a device must limit its inrush current [SLVS490 p24] |
| SC07 | a crystal pin has no capacitor to ground | The crystal needs its nominal load capacitance [AN2867 p12-13] |
| SC08 | an op-amp output reaches a connector with no resistor, or only 0 ohm | Load capacitance takes phase margin away; a series resistor isolates it [SLYT858 p3-4]. At 25 degrees the overshoot is about 48 % [SLOA020 p20] |
| SC09 | two chips share a signal but no supply | A signal into an unpowered chip feeds its supply through the protection diode [SCDA015 p1] and may damage it [MCHPIO 1.3] |
| SC10 | a rail given with `--fall` drops sooner than needed | I = C dV/dt [SLVA670 p2] |
| SC11 | a rail given with `--rise` takes more current than the source gives | I = C dV/dt [SLVA670 p2] |
| SC12 | a relay coil switched by a transistor has no diode | A 12 V relay can make 1000 to 1500 V at turn-off [TESUPP] |
| SC13 | a capacitor's printed rating is below the voltage across it | The part's own rating |
| SC14 | a chip's supply rail has no capacitor to ground | An LDO needs its output capacitor for stability [SLYT194 p1]; ST asks for 100 nF at each VDD pin of its STM32F7 [AN4661 p11] |
| SC15 | SDA meets SCL, or TX meets TX | Interface pins with different jobs must not be mixed [TYPEDSCH p5, p12] |
| SC16 | a chip's supply is outside the range given with `--limits` | The datasheet page that you give |
| SC17 | a battery feeds a chip directly | A reversed battery needs a diode or a MOSFET in the path [SLVA139 p1-2] |
| SC18 | a named net has one pin | **Principle**: the name was meant to connect something |

## Check by hand, with the datasheet open

The script cannot do these. They find more than the script does.

| Look at | Question | Basis |
|---|---|---|
| Each chip | Does every pin match the typical application circuit, pin number by pin number? | **Principle** |
| Each supply pin | Range, and the order in which supplies must come and go | the datasheet |
| Each boot or strap pin | Which level at reset, and does anything outside pull it the other way? | the datasheet |
| Power loss | Which part must act before its supply is gone (mute, relay, memory write)? How long does the supply last? | [SLVA670 p2] |
| Relay used as a mute or a safety switch | The release time, **with** the coil diode: a plain diode slows it | [TELIFE] |
| LDO with a very old design | Does it need capacitor ESR within a window? New ones usually do not | [SLVA115 p2-3] |
| Large ceramic capacitors | Capacitance at the working voltage. After 1000 h at 40 % of the rated voltage three makers' X7R parts had lost more than 20 %; the test is by the fourth maker | [VISHAY45263 p4] |
| I2C bus with a part that can be off | Its pins must float when it has no supply | [UM10204 p33] |

## Formulas of sch_calc.py

| Command | Formula | Basis |
|---|---|---|
| pullup | Rmin = (VDD - VOL) / IOL; Rmax = tr / (0.8473 Cb) | [SLVA689 p3], [UM10204 p50] |
| | VOL 0.4 V at 3 mA above 2 V, else 0.2 VDD at 2 mA; tr 1000, 300, 120 ns; Cb 400, 400, 550 pF | [UM10204 p43-44] |
| inrush, holdup | I = C dV/dt, and the same for t | [SLVA670 p2] |
| crystal | gmcrit = 4 ESR (2 pi F)^2 (C0 + CL)^2; margin gm / gmcrit above 5 | [AN2867 p13] |
| caps | CL - Cs = CL1 CL2 / (CL1 + CL2) | [AN2867 p13] |
| gate | RGS < VTH / (CGD dv/dt) | [SLUA618 p21 eq 20] |
| riso | Riso = 1 / (2 pi f CL), f = where the loaded open-loop gain is 0 dB. For extra margin use the frequency where it is 20 dB | [SLYT858 p4] |

`holdup` assumes a constant current. A converter that keeps its output power
draws more current as its input falls, so the real time is shorter. `--fall`
counts only the capacitors on the named rail; capacitors in front of a regulator
help too, so the real time can also be longer. Settle a close result on a scope.

## Errors found in the sources

- [SLVA115 p3] prints 72.3 kHz for 0.1 ohm and 2.2 uF. Its own equation 1 gives
  723 kHz. Use the equation.

## Sources

| Key | Source | Kind | Link |
|---|---|---|---|
| UM10204 | NXP, I2C-bus specification and user manual, rev 7.0, 2021 | bus specification | https://www.nxp.com/docs/en/user-guide/UM10204.pdf |
| SLVA689 | TI SLVA689A, I2C Bus Pullup Resistor Calculation | manufacturer | https://www.ti.com/lit/pdf/slva689 |
| SCBA004 | TI SCBA004E, Implications of Slow or Floating CMOS Inputs | manufacturer | https://www.ti.com/lit/pdf/scba004 |
| SLUA618 | TI SLUA618A, Fundamentals of MOSFET and IGBT Gate Driver Circuits | manufacturer | https://www.ti.com/lit/pdf/slua618 |
| AN2867 | ST AN2867 rev 25, Guidelines for oscillator design | manufacturer | https://www.st.com/resource/en/application_note/an2867-guidelines-for-oscillator-design-on-stm8afals-and-stm32-mcusmpus-stmicroelectronics.pdf |
| AN5225 | ST AN5225 rev 7, Introduction to USB Type-C, quoting the USB standard | manufacturer | https://www.st.com/resource/en/application_note/an5225-introduction-to-usb-typec-power-delivery-for-stm32-mcus-and-mpus-stmicroelectronics.pdf |
| SLVA670 | TI SLVA670A, Managing Inrush Current | manufacturer | https://www.ti.com/lit/pdf/slva670 |
| SLVS490 | TI SLVS490K, TPS206x, quoting the USB standard | datasheet | https://www.ti.com/lit/pdf/slvs490 |
| SLYT858 | J. Madalvanos, Basic operational amplifier stability, Analog Design Journal 3Q 2024 | manufacturer | https://www.ti.com/lit/pdf/slyt858 |
| SLOA020 | TI SLOA020A, Stability Analysis of Voltage-Feedback Op Amps, 2001 | manufacturer | https://www.ti.com/lit/pdf/sloa020 |
| SCDA015 | TI SCDA015, Eliminate Power Sequencing With Powered-Off Protection | manufacturer | https://www.ti.com/lit/pdf/scda015 |
| MCHPIO | Microchip, 8-bit MCU design checklist, section 1.3 | manufacturer | https://onlinedocs.microchip.com/oxy/GUID-D6FD9F43-8DC4-476E-A55E-AA21FA1CC865-en-US-4/GUID-E76F3635-A8C2-4E47-B408-07867944877A.html |
| TESUPP | TE Connectivity, The Application of Relay Coil Suppression with DC Relays | manufacturer, web page | https://www.te.com/en/products/relays-and-contactors/electromechanical-relays/intersection/relay-coil-suppression-dc-relays.html |
| TELIFE | TE Connectivity, Coil Suppression Can Reduce Relay Life | manufacturer, web page | https://www.te.com/en/products/relays-and-contactors/electromechanical-relays/intersection/coil-suppression-relay-life.html |
| SLYT194 | E. Rogers, Stability analysis of low-dropout linear regulators, Analog Applications Journal | manufacturer | https://www.ti.com/lit/pdf/slyt194 |
| SLVA115 | TI SLVA115A, ESR, Stability, and the LDO Regulator | manufacturer | https://www.ti.com/lit/pdf/slva115 |
| SLVA139 | TI SLVA139, Reverse Current/Battery Protection Circuits, 2003 | manufacturer | https://www.ti.com/lit/pdf/slva139 |
| VISHAY45263 | Vishay 45263, Time-Dependent Capacitance Drift of X7R MLCCs | manufacturer, compares its own part with others | https://www.vishay.com/docs/45263/timedepcapdrix7rmlccexptoconstdcbiasvolt.pdf |
| AN4661 | ST AN4661 rev 5, STM32F7 hardware development; valid for that family | manufacturer | https://www.st.com/resource/en/application_note/an4661-getting-started-with-stm32f7-series-mcu-hardware-development-stmicroelectronics.pdf |
| TYPEDSCH | Garza and Swanson, TypedSchematics, study with 7 people | preprint | https://arxiv.org/abs/2509.14576 |

## Looked for and not readable

These would be stronger evidence. No number here comes from them.

- Vittoz, Degrauwe, Bitz, IEEE JSSC 23(3), 1988, doi 10.1109/4.318 (crystal
  oscillators): abstract only.
- Booth et al., CHI 2016, doi 10.1145/2858036.2858533 (wiring errors of
  beginners): the open copy refused the download.
- The USB 2.0 and USB Type-C standards themselves: read through ST and TI.
- A peer-reviewed measurement of capacitance against DC bias: none found.

Rincon-Mora and Allen, IEEE JSSC, 1998 (LDO) was opened. It supports the general
point that the output capacitor sets the dominant pole, but gives no limit that
a schematic check can use.
