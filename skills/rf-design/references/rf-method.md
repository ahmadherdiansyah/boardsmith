# RF: rules, formulas and sources

Citations: `[KEY pN]` is page N of the PDF, counted from its first page. Keys and links are in the
Sources table. Only pages that were really read are cited. A line without a key is plain physics or
arithmetic and says so.

## Range

| Rule | Source |
|---|---|
| Plan with 10 to 20 dB of margin; fading alone can take 15 dB | [SWRA479 p10] |
| In free space 6 dB more doubles the range | [SWRA479 p10] |
| Near the ground a reflected wave cancels the direct one: far away, loss grows by 12 dB per doubling, and antenna height helps | [SWRA479 p5] [SWRA479 p16]; the 12 dB follows from the two-ray formula |
| A lower frequency reached farther in one city test: 2 km at 433/470 MHz against 1.3 km at 868 MHz, antennas at 1.2 m | [SWRA479 p19] |
| ERP is EIRP minus 2.15 dB: check which one a limit means | [SWRA048 p2] |

## Receiver

| Rule | Source |
|---|---|
| Loss in front of the first amplifier adds to the noise figure dB for dB | follows from [STEER4] |
| With enough gain in the first amplifier the later stages hardly count: 20 dB / 2 dB, then a 3 dB filter, gives 2.03 dB | [STEER4] |
| The last stage usually sets the IP3; plan with products that add in phase | [STEER7] |

## Antenna and matching

| Rule | Source |
|---|---|
| VSWR 1.5 is good; above 2 (return loss 9.5 dB) review the matching | [SWRA161 p7] |
| Whip, PCB, chip antennas: compare size, cost and performance before the layout | [SWRA161 p8] |
| Quarter-wave whip: 30 to 36.5 ohm, 173 mm at 434, 86.5 mm at 868, 82 mm at 915 MHz | [SWRA046 p14] |
| On a PCB it is shorter: 100.5 mm instead of 173 mm at 434 MHz | [SWRA046 p14] |
| A short whip has little radiation resistance; a small loop less than 1 ohm | [SWRA046 p14] [SWRA046 p19] |
| Yagi: 7.1 dB over a dipole at 0.4 wavelengths, 9.2 at 0.8, 12.25 at 2.2, 14.2 at 4.2 (measured) | [NBS688 p17] |
| An L network has no free choice of Q: the two resistances fix it | [STEER64] |

## Formulas

| Command | Formula | Source |
|---|---|---|
| link | loss = 20 log(4 pi d f/c); received = tx + gt + gr - loss | [P525 p5] [SWRA479 p4] |
| ground | direct wave minus the wave reflected by flat ground, coefficient -1 | [SWRA479 p5] |
| field | E(dBuV/m) = EIRP(dBW) - 20 log d(km) + 74.8 | [P525 p6] |
| noise | F = F1 + (F2 - 1)/G1 + (F3 - 1)/(G1 G2) ... ; floor = kTB F at 290 K | [STEER4] |
| intercept | in phase: 1/sqrt(OIP3) adds up, each divided by sqrt(gain after it); random phase: 1/OIP3 adds up | [STEER7] |
| filter | g-values of the low-pass prototype; C = g/(w R), L = g R/w | [STEER2] |
| match | Q = sqrt(high/low - 1); Xseries = Q low; Xshunt = high/Q | [STEER64] |
| mismatch | VSWR = (1 + G)/(1 - G); RL = -20 log G; loss = -10 log(1 - G^2) | [SWRA046 p9] |
| antenna | half and quarter wavelength; R = 395 (l/w)^2 below w/8, 1220 (l/w)^2.5 up to w/4 | [SWRA046 p14] |

The self-check rebuilds every filter and L network as a circuit and compares its attenuation.
The formula for w/8 to w/4 jumps from 6.2 to 6.7 ohm at w/8: it is an approximation.

## Errors found in the sources

- STEER4, example 4 prints 1.995 + (3.981 - 1)/10 = 2.393 and 3.79 dB. That sum is 2.293, so
  3.60 dB. This calculator gives 3.60 dB.

## Sources

| Key | Source | Kind | Link |
|---|---|---|---|
| P525 | ITU-R P.525-5, Calculation of free-space attenuation, 2024 | standard | https://www.itu.int/rec/R-REC-P.525-5-202411-I/en |
| SWRA479 | TI SWRA479A, Achieving Optimum Radio Range | manufacturer | https://www.ti.com/lit/pdf/swra479 |
| SWRA046 | TI SWRA046A, ISM-Band and Short Range Device Antennas | manufacturer | https://www.ti.com/lit/pdf/swra046 |
| SWRA048 | TI SWRA048, ISM-band and SRD regulations (dated: check the present law) | manufacturer | https://www.ti.com/lit/pdf/swra048 |
| SWRA161 | TI SWRA161B (AN058), Antenna Selection Guide | manufacturer | https://www.ti.com/lit/pdf/swra161 |
| NBS688 | NBS Technical Note 688, Yagi Antenna Design, 1976 | government laboratory | https://nvlpubs.nist.gov/nistpubs/Legacy/TN/nbstechnicalnote688.pdf |
| STEER2 | M. Steer, Microwave and RF Design IV: Modules, section 2.7 | book, open | https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_IV%3A_Modules_(Steer)/02%3A_Filters |
| STEER4 | the same, section 4.3 | book, open | https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_IV%3A_Modules_(Steer)/04%3A_Noise_Distortion_and_Dynamic_Range/4.03%3A_Noise_Characterization |
| STEER7 | the same, section 7.2 | book, open | https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_IV%3A_Modules_(Steer)/07%3A_Cascade_of_Modules/7.02%3A_Nonlinear_Distortion_of_a_Cascaded_System |
| STEER64 | M. Steer, Microwave and RF Design III: Networks, section 6.4 | book, open | https://eng.libretexts.org/Bookshelves/Electrical_Engineering/Electronics/Microwave_and_RF_Design_III_-_Networks_(Steer)/06%3A_Chapter_6/6.4%3A_The_L_Matching_Network |

## Looked for and not readable

- ITU-R P.372 (radio noise from outside): too large to load. Below about 100 MHz outside noise can
  exceed the receiver's own; this skill gives no number for it.
