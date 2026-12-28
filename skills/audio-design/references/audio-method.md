# Audio method and sources

A key and page in square brackets is the page of the source in the table at the end. Pages of PDFs are
PDF pages unless a printed page is given. **Principle** marks advice whose
source gives no number; do not add one.

## Speaker output

| Rule | Basis |
|---|---|
| A bridge output reaches at most Vdd peak, so a clean sine gives Vdd²/(2R). The datasheet's figure at 1 % distortion is lower: MAX98357 gives 1.4 W into 8 ohm at 5 V, against 1.56 W | Ohm's law; [MAX98357 p5] |
| A single-ended output needs a DC blocking capacitor and gives a quarter of the bridge's power | [SLAA701 p3] |
| LC filter, one coil per leg: L = (R/2)·√2/ω, C to ground on each leg = 1/(ω·(R/2)·√2), or half of it across the speaker | [SLAA701 p9-11, p17], same result in [SLYT199 p3] |
| Q = (R/2)·√(C/L); choose about 0.71. A speaker of higher impedance than the filter was made for makes it peak | [SLAA701 p7, p9, p17] |
| AD modulation (the outputs switch in opposite phase) needs the LC filter: without it the speaker gets the whole switching signal at idle | [SLAA701 p5, p21] |
| Peak ripple in the coil at idle = Vdd/(8·L·fsw). Rate the coil above the DC and AC currents together, and do not work near Isat, where the inductance is already down | [SLAA701 p19, p22], [SLYT199 p3] |
| A class 2 ceramic loses about the same share of its capacitance as the share of its rated voltage across it. This is a first guess; use the maker's curve | [SLAA701 p32] |
| "Filterless" amplifiers rely on the speaker's own inductance; the track and cable to the speaker are then likely the largest radio source. A ferrite bead in series, close to the amplifier, with a capacitor behind it helps | [SNAA050 p5], [SLOA216 p4-5] |

Layout:

| Rule | Basis |
|---|---|
| Filter or beads as close to the output pins as possible, small loops, short tracks to the speaker | principle: [SLAA896 p7], [SLOA216 p4] |
| No other signal beside a switching output, nor on the next layer without ground between them | principle: [SLAA896 p5] |
| Smallest supply capacitor less than 1 mm from the pin, larger ones right behind it | [SLAA896 p4], for the TAS2xxx parts |
| 1 nF and 0.1 uF at the supply pins, then a bulk capacitor. The bulk part's ESR usually sets the ripple, not its capacitance | [SLOA216 p4], [SLYT199 p2] |
| Output tracks at least 30 mil (0.76 mm) wide on two layers, both legs the same length | [SLAA896 p7], for amplifiers of the TAS2562 class (about 6 W). For a small amplifier calculate the loss instead |
| Speaker voltage sense taken at the speaker terminals, as a pair | [SLAA896 p6] |

## Microphone and line input

| Rule | Basis |
|---|---|
| 94 dB SPL = 1 Pa; pressure = 20 uPa·10^(SPL/20); voltage = 10^(sensitivity/20) V/Pa | [TIDU765 p5], [AN1534 p1-2] |
| Set the gain for the loudest wanted sound, not for speech | [TIDU765 p5] |
| Bias resistor = (Vcc − Vmic)/Imic | [TIDU765 p6] |
| Filter the bias supply with an RC well below 20 Hz; it feeds straight into the signal | [TIDU765 p6], [AN1534 p1-3] |
| Own noise in dB SPL = 94 − SNR. A digital microphone reaches full scale at 94 − sensitivity in dBFS | [AN4426 p13-14] |
| Op-amp slew rate ten times 2·pi·20 kHz·Vpeak | [TIDU765 p8] |
| The feedback capacitor is C0G or film; X7R there distorts. X7R also turns vibration into signal | [TIDU765 p8] |
| Supply noise: look up PSR, measured with 100 mVpp at 217 Hz, the rhythm of a GSM phone | [AN4426 p16] |
| Input tracks between capacitor and amplifier as short as possible, and away from the outputs and above all from the coils | principle: [SLYT199 p4] |

## Coupling

| Rule | Basis |
|---|---|
| Corner = 1/(2·pi·R·C). For an allowed droop at frequency f: corner = f·√(1/ratio² − 1); 0.5 dB at 20 Hz needs 7 Hz | [TIDU765 p7] |
| X7R and X5R distort most at the corner, and the effect starts far above it: 4.7 uF with 2.5 kohm has its corner at 13 Hz and distorts from about 400 Hz | [SLYT796 p2] |
| With such a ceramic, put the corner two decades below the band. Otherwise C0G up to about 1 uF, film, or electrolytic. Polarised parts need the right DC bias | [SLYT796 p3-4] |
| In a filter the effect is large: in a 1 kHz Sallen-Key at 1 V rms, X7R 1206 was up to 35 dB worse than C0G, and 0603 about 10 dB worse again | [CALDWELL13 p3] |

## Clocks

| Rule | Basis |
|---|---|
| I2S: high and low at least 0.35 of the clock period each, data valid within 0.8, set-up at least 0.2, hold at least 0. The word select changes one bit clock before the first bit | [UM11732 p4-7] |
| Check the ratio and the sample rate against the part. MAX98357: 32, 48 or 64 bit clocks per frame, and no 11.025, 12, 22.05 or 24 kHz | [MAX98357 p6, p16] |
| MAX98357: never stop the word clock while the bit clock runs; the output can go to a large DC voltage | [MAX98357 p16] |
| PCM510x: master clock from its table, up to 50 MHz, or tie the pin low and let its PLL use the bit clock | [SLAS859 p24-25] |
| Jitter limits the SNR of a sine to −20·log(2·pi·f·jitter) | [SLYT075 p2] |
| 121 ps at 20 kHz is the arithmetic limit for 16 bits. In listening tests with music nobody heard 250 ns of **random** jitter, 6 listeners heard 500 ns. The same paper cites 30 ns as the smallest audible sine-shaped jitter under special conditions | [ASHIHARA05 p50, p52-53] |

So the converter's datasheet sets the jitter requirement, not the ear.

## Ground and shields

| Rule | Basis |
|---|---|
| One continuous ground plane, no slots. A solid plane worked as well as the other schemes TI tried on a class D board | [SLYT199 p4], [SLOA216 p4] |
| Return current of the output stage and its filter must not cross the input's ground: arrange the parts, do not cut the plane | principle: [SLYT199 p4], [SBOA128 p3] |
| A cable shield goes to the metal case, or to the connector's shell, by the shortest path; not through a track to the circuit's ground. At 60 MHz 1 cm is already about 2 ohm | [RANE165 p2], after Muncy 1994 |
| Single point ground suits audio frequencies, many points suit radio. A capacitor from shield to case at one end gives both | [RANE165 p4] |

## Radio pickup

| Rule | Basis |
|---|---|
| Radio frequency at an op-amp input is rectified by its first junctions: it comes out as an offset, and the amplifier multiplies it. A carrier that switches on and off becomes a buzz | [SBOA128 p4]; the last step follows from it |
| The error grows with the **square** of the radio voltage: 6 dB less at the pin gives 12 dB less buzz | [CROVETTI21 s2.2] |
| An ordinary audio low-pass does not stop it by itself: above tens of MHz the parasitics let it through | [CROVETTI21 s2]. Put a small C0G capacitor right at the input pin and check its self-resonance against the transmitter's frequency |
| A track is an efficient antenna from a quarter wavelength, 300/(f·√Er)/4, and picks up below that too | [SNAA050 p2] |
| Compare op-amps by EMIRR at the transmitter's frequency | [SBOA128 p2, p4] |
| Of more than 45 condenser microphones, nearly all were disturbed by a cell phone | [RANE165 p3] |

## Pop

| Rule | Basis |
|---|---|
| Unequal networks on the two inputs discharge at different speeds, and the difference is amplified. Make them equal, also for a single-ended source | [SLOA142 p1-2] |
| Leave time to discharge before the next start. In TI's example 0.4 s popped and 4 s did not; two 47 kohm resistors made 0.13 s enough | [SLOA142 p2-3] |
| Mute, then stop the clocks, then remove the supply. An abrupt reset, a clock error or a supply dip gives the loudest pop | [SLAAED0 p4]; the order follows from it |

## Errors found in the sources

- SNAA050 p2 prints 16.7 cm as the quarter wave at 200 MHz. Its own formula
  gives 37.5 cm in air and 17.1 cm in Er 4.8. The calculator uses the formula.
- SLAA896 p7-8 lists 9.68 mohm per inch for a 30 mil track of 1 oz copper.
  From the resistivity of copper it is 16.4. The table may count copper on two
  layers or plating; the calculator uses the resistivity [HB100 p17].
- AN1534 p2 equates 1 Pa with 110 dB. 1 Pa is 94 dB SPL; its other formulas are right.

## Sources

All were read in full text, on the pages cited, except where noted.

| Key | Source | Kind | Link |
|---|---|---|---|
| ASHIHARA05 | K. Ashihara et al., Detection threshold for distortions due to jitter on digital audio, Acoust. Sci. & Tech. 26(1), 50-54, 2005 (printed pages) | journal | https://www.jstage.jst.go.jp/article/ast/26/1/26_1_50/_article |
| CROVETTI21 | P. Crovetti, F. Musolino, Digital suppression of EMI-induced errors, Electronics 10(17), 2096, 2021 (sections 1-2 read; its results were not) | journal | https://www.mdpi.com/2079-9292/10/17/2096 |
| HB100 | NBS Handbook 100, Copper Wire Tables, 1966 | book (US standards bureau) | https://nvlpubs.nist.gov/nistpubs/Legacy/hb/nbshandbook100.pdf |
| UM11732 | NXP, I2S bus specification, rev 3.0, 2022 | interface specification | https://www.nxp.com/docs/en/user-manual/UM11732.pdf |
| CALDWELL13 | J. Caldwell, Signal distortion from high-K ceramic capacitors, EDN, 16 June 2013 | trade magazine, measured | https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/14/Signal_2D00_distortion_2D00_from_2D00_high_2D00_K_2D00_ceramic_2D00_capacitors.pdf |
| RANE165 | J. Brown, Pin 1 Revisited, RaneNote 165, 2003; reports N. Muncy, 97th AES Convention, 1994 (Muncy's paper itself was not read) | industry note | https://www.ranecommercial.com/legacy/pdf/ranenotes/Pin_1_Revisited.pdf |
| SLYT796 | Z. Kaye, Selecting capacitors to minimize distortion in audio applications, TI Analog Design Journal, 3Q 2020 | manufacturer, measured | https://www.ti.com/lit/pdf/slyt796 |
| SLYT199 | R. Palmer, T. Darling, Power supply decoupling and audio signal filtering for the class-D audio power amplifier, TI, 1999 | manufacturer | https://www.ti.com/lit/pdf/slyt199 |
| SLYT075 | E. Bartolome et al., Clocking high-speed data converters, TI | manufacturer | https://www.ti.com/lit/pdf/slyt075 |
| SLAA701 | TI, LC filter design, SLAA701B | manufacturer | https://www.ti.com/lit/pdf/slaa701 |
| SLAA896 | TI, PCB layout guidelines for TAS2xxx, 2020 | manufacturer, own parts | https://www.ti.com/lit/pdf/slaa896 |
| SLOA216 | TI, TPA3140D2 design considerations for EMC, 2015 | manufacturer, own part | https://www.ti.com/lit/pdf/sloa216 |
| SLOA142 | TI, Single-ended input pop reduction for TPA6203A1, 2009 | manufacturer, own part | https://www.ti.com/lit/pdf/sloa142 |
| SLAAED0 | TI, TAS27xx introduction to click and pop noise, 2024 | manufacturer, own parts | https://www.ti.com/lit/pdf/slaaed0 |
| SNAA050 | TI, Managing EMI in class D audio applications, SNAA050B | manufacturer | https://www.ti.com/lit/pdf/snaa050 |
| SBOA128 | TI, EMI rejection ratio of operational amplifiers, SBOA128A | manufacturer | https://www.ti.com/lit/pdf/sboa128 |
| TIDU765 | J. Caldwell, Single-supply electret microphone preamplifier, TI, 2015 | manufacturer, built and measured | https://www.ti.com/lit/pdf/tidu765 |
| AN1534 | ST, TS971 based electret microphone amplifier, 2002 | manufacturer | https://www.st.com/resource/en/application_note/an1534-ts971-based-electret-condenser-microphone-amplifier-stmicroelectronics.pdf |
| AN4426 | ST, Tutorial for MEMS microphones | manufacturer | https://www.st.com/resource/en/application_note/an4426-digital-mems-microphones-in-beamforming-applications-stmicroelectronics.pdf |
| MAX98357 | Analog Devices, MAX98357A/B datasheet | datasheet | https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf |
| SLAS859 | TI, PCM510xA datasheet, SLAS859C | datasheet | https://www.ti.com/lit/ds/symlink/pcm5102a.pdf |

Looked for and not readable, so nothing here rests on them: Maxim notes AN3660,
AN3880 and AN4079 on GSM buzz, D. Self's Small Signal Audio Design, Muncy's AES paper.
