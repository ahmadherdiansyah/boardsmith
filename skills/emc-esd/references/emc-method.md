# EMC and ESD: rules, formulas and sources

Citations: `[KEY pN]` is page N of the PDF, counted from its first page. Keys and links are in the
Sources table. Only pages that were really read are cited. A line without a key is plain physics or
arithmetic and says so.

## Limits (USA, unintentional radiators)

| MHz | Class B at 3 m, uV/m | Class A at 10 m, uV/m |
|---|---|---|
| 30-88 | 100 | 90 |
| 88-216 | 150 | 150 |
| 216-960 | 200 | 210 |
| above 960 | 500 | 300 |

Source [FCC109]. At an edge the lower value counts. Class B is for homes.

| MHz | Class B quasi-peak / average, dBuV | Class A |
|---|---|---|
| 0.15-0.5 | 66 to 56 / 56 to 46, falling with log f | 79 / 66 |
| 0.5-5 | 56 / 46 | 73 / 60 |
| 5-30 | 60 / 50 | 73 / 60 |

Source [FCC107]; for products on the mains, not for those that only run on batteries.

| Highest clock, MHz | Radiated test up to |
|---|---|
| below 1.705 | 30 MHz |
| 1.705-108 | 1 GHz |
| 108-500 | 2 GHz |
| 500-1000 | 5 GHz |
| above 1000 | 5 times the clock, at most 40 GHz |

Source [FCC33].

## Emission

| Rule | Source |
|---|---|
| Twice the loop area is 6 dB more, twice the frequency 12 dB more | [LEMCRAD] |
| A cable needs only a few uA of common-mode current to reach the limit | [LEMCRAD] |
| A slower edge lowers the high harmonics: 0.8 to 1.6 ns took the 11th of a 50 MHz clock from 0.04 to 0.008 V | [LEMCTIME] |
| Keep ground tracks short: length to width at most 3 to 1 | [SZZA009 p8] |
| Two layers: make the ground a grid | [SZZA009 p12] |
| Tie unused inputs to ground or supply | [SZZA009 p6] |
| At an output cable: ferrite bead, 0.1 uF inside and 1 nF outside | [SZZA009 p14] |
| Tests are made at 3 or 10 m | [SNLA466 p5] |

## ESD

| Rule | Source |
|---|---|
| The gun: 150 pF through 330 ohm | [SNLA466 p13] |
| 8 kV gives 30 A within 0.8 ns: every 0.25 nH adds about 10 V | [SLVA680 p4] |
| Diode beside the connector; route the line through its pad, no stub | [SLVA680 p4-7] [SLVAEX9 p3] |
| No via between connector and diode | [SLVA680 p4-7] |
| Ground pad to a plane on the same layer, vias right beside it to the other planes | [SLVA680 p7] [SLVAEX9 p5] |
| Corners of the unprotected line at most 45 degrees | [SLVA680 p5-6] |
| Working voltage at or above the signal; clamping voltage below the chip's absolute maximum | [SLVAF82 p3] |

| Bus | Capacitance of the diode | Source |
|---|---|---|
| USB 1.1 | below 20 pF | [SLVAF82 p3] |
| USB 2.0, 480 Mbit/s | below 4 pF | [SLVAF82 p5] |
| 5 Gbit/s | below 0.5 pF | [SLVAF82 p7] |
| 10 Gbit/s | below 0.3 pF | [SLVAF82 p9] |
| 20 Gbit/s | below 0.25 pF | [SLVAF82 p11] |

## Formulas

| Command | Formula | Source |
|---|---|---|
| harmonics | 2 A d sinc(n d) sinc(n tr/T), with sinc(x) = sin(pi x)/(pi x) | [LEMCTIME] |
| loop | E = I A 377 b^2/(4 pi r), b = 2 pi/wavelength; above 377 ohm V/377 instead of I; x 2 for the floor | [LEMCRAD] |
| cable | E = 377/2 I (l/wavelength)/r; x 2 for the floor | [LEMCRAD] |
| esd | V = Vbr + Rdyn I + L di/dt | [SLVA680 p4] |

`cable` stops the length at half a wavelength, because the ends of a longer cable no longer add in
phase. That step, and moving a limit to another distance with 1/r, are this tool's own.

## Errors found in the sources

- LEMCRAD, example 1: the caption says 1.8 V and example 3 repeats 134 uV/m. The calculation uses
  0.18 V and gives 13.4 uV/m; that is the value used in the self-check.

## Sources

| Key | Source | Kind | Link |
|---|---|---|---|
| FCC109 | 47 CFR 15.109, Radiated emission limits | law | https://www.law.cornell.edu/cfr/text/47/15.109 |
| FCC107 | 47 CFR 15.107, Conducted limits | law | https://www.law.cornell.edu/cfr/text/47/15.107 |
| FCC33 | 47 CFR 15.33, Frequency range of radiated measurements | law | https://www.law.cornell.edu/cfr/text/47/15.33 |
| LEMCRAD | T. Hubing, LearnEMC, Electromagnetic Radiation | web tutorial by a professor of EMC | https://learnemc.com/electromagnetic-radiation |
| LEMCTIME | T. Hubing, LearnEMC, Time/Frequency Domain | web tutorial by a professor of EMC | https://learnemc.com/time-frequency-domain |
| SLVA680 | TI SLVA680A, ESD Protection Layout Guide | manufacturer | https://www.ti.com/lit/pdf/slva680 |
| SLVAEX9 | TI SLVAEX9B, ESD Packaging and Layout Guide | manufacturer | https://www.ti.com/lit/pdf/slvaex9 |
| SLVAF82 | O. Oji, TI SLVAF82B, ESD and Surge Protection for USB Interfaces | manufacturer | https://www.ti.com/lit/pdf/slvaf82 |
| SZZA009 | TI SZZA009, PCB Design Guidelines for Reduced EMI, 1999 | manufacturer, old | https://www.ti.com/lit/pdf/szza009 |
| SNLA466 | H. Lin, TI SNLA466A, Optimizing EMC Performance in Industrial Ethernet Application | manufacturer | https://www.ti.com/lit/pdf/snla466 |

## Looked for and not readable

- Three papers on gaps in ground planes (Clemson, JEES 2022, UNIST): pages did not load. The rule
  against crossing a gap is in pcb-judge with its own sources.
- CISPR 32 and EN 55032 themselves: not free. Only what SNLA466 says about them is used.
