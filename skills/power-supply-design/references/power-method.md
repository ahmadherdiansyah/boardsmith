# Power supply: rules, formulas and sources

Citations: `[KEY pN]` is page N of the PDF, counted from its first page. Keys and links are in the
Sources table. Only pages that were really read are cited. A line without a key is plain physics or
arithmetic and says so.

## Coil and switch

| Rule | Source |
|---|---|
| Ripple of 20 to 40 % of the output current is a normal start; a coil from the datasheet wins | [SLVA477 p3] [SLVA372 p4] |
| The coil must not saturate at its peak current: load plus half the ripple | [SLVA477 p2-3] [SLVA157 p2] |
| Use the minimum current limit of the datasheet, not the typical one | [SLVA477 p3] |
| A boost switch carries far more than the load: the load divided by (1 - D) | [SLVA372 p3] |
| Buck chip as a negative supply: less output current than as a buck | [SLVAFC5 p4-5] |
| In that circuit the chip's ground pin sits at the negative output, so the chip sees input plus output | plain circuit analysis |

## Capacitors

| Rule | Source |
|---|---|
| X5R or better at the output; chips with internal compensation want the L and C of their datasheet | [SLVA477 p5] |
| A ceramic capacitor loses capacitance at its DC voltage: calculate with what is left | [SLTA055 p3] |
| Keep the ceramic input ripple below 75 mV peak to peak (TI, about its own modules) | [SLTA055 p2] |
| Too little ceramic at the input: 18 uF instead of 84 uF gave 350 mV of ripple | [SLTA055 p3-4] |
| Check the RMS current of the input capacitor as well as its size | [SLYT670 p2-3] |
| A sudden load needs bulk capacitance besides the ceramics | [SLTA055 p5-6] |

## Linear regulators

| Rule | Source |
|---|---|
| Heat = (input - output) x current; use the highest input and the lowest output | [SLVA118 p3] [SLVA118 p18] |
| Junction = air + heat x theta; theta belongs to the maker's test board | [SLVA118 p5] |
| The input must stay above output + dropout | [SLVA118 p16] |
| For a sleeping battery product the regulator's own current matters more than its efficiency | [SLVA118 p15] |

## Input filter and cable

| Rule | Source |
|---|---|
| A regulated converter takes more current when its input falls: a negative resistance | [SNVA801 p8-9] [AZZANO p2] |
| With an LC filter in front it can oscillate. Worst: heavy load, large duty cycle, only ceramic capacitors | [SNVA801 p10] |
| Two cascaded converters became unstable in a laboratory test when their impedances overlapped | [ALDHAHERI sec 1-2] |
| The filter's output impedance must stay below the converter's input impedance at every frequency (Middlebrook) | [ALDHAHERI sec 1] |
| Cure: a damping capacitor of at least 4 x C with a series resistance of about sqrt(L/C) | [SNVA489 p6] [SNVA801 p10] |
| Rate an electrolytic damping capacitor at least 25 % above the highest input | [SNVA489 p6] |
| A live cable and a ceramic capacitor ring: up to twice the input voltage | [SLUAAL8 p2] |
| Cure: a series RC beside the input (TI uses 2 ohm and 2.2 uF on one charger), or a TVS diode that stands off above the highest working voltage and clamps below what harms the chip | [SLUAAL8 p4-5] |

## Formulas

| Command | Formula | Source |
|---|---|---|
| buck | D = Vout/(Vin eff); dI = (Vin - Vout) D/(fs L); L = Vout (Vin - Vout)/(dI fs Vin) | [SLVA477 p2-3] |
| buck | ripple = dI/(8 fs C) + ESR dI; overshoot = Istep^2 L/(2 Vout C) | [SLVA477 p5] |
| boost | D = 1 - Vin eff/Vout; Ipeak = dI/2 + Iout/(1 - D); ripple = Iout D/(fs C) + ESR (Iout/(1 - D) + dI/2) | [SLVA372 p2-6] |
| invert | D = Vout/(Vout + Vin)/eff with Vout as a positive number; Iout = (Ilim - dI/2)(1 - D) | [SLVAFC5 p4-5] |
| divider | current at least 100 x the pin current; R1 = R2 (Vout/Vref - 1) | [SLVA477 p4-5] |
| cin | C = D (1 - D) Iout/(dV fs); Irms = Iout sqrt(D ((1 - D) + r^2/12)), r = (1 - D) Vout/(L fs Iout) | [SLYT670 p2] |
| bulk | dIin = dIout Vout/(Vin eff); C = 1.21 dIin^2 L/dV^2 | [SLTA055 p5-6] |
| emi | Att = 20 log(ripple/1 uV) - limit; Ca = Cin/(Cin L (2 pi fs/10)^2 - 1); Cb = (10^(Att/40)/(2 pi fs))^2/L; the larger one | [SNVA489 p5-6] |
| stable | Rin = Vin^2/P; L/(C Rin) < R < Rin | [SNVA801 p10] [AZZANO p8] |
| hotplug | Vin (1 + exp(-pi z/sqrt(1 - z^2))), z = R/2 sqrt(C/L); no ringing from R = 2 sqrt(L/C) | [SLUAAL8 p2-4] |

The self-check compares `stable` and `hotplug` with a simulation in time of the same circuit.

## Errors found in the sources

- SNVA489 p7 and p9 print 2.5 uF and 6.4 uF for the second filter capacitor. Its own equation 5
  gives 3.96 uF and 4.74 uF. The first capacitor is the larger one in both examples, so the
  examples' final choice does not change. This calculator follows the equation.

## Sources

| Key | Source | Kind | Link |
|---|---|---|---|
| SLVA477 | TI SLVA477C, Basic Calculation of a Buck Converter's Power Stage | manufacturer | https://www.ti.com/lit/pdf/slva477 |
| SLVA372 | TI SLVA372D, Basic Calculation of a Boost Converter's Power Stage | manufacturer | https://www.ti.com/lit/pdf/slva372 |
| SLVAFC5 | TI SLVAFC5, TPS629210-Q1 in an Inverting Buck-Boost Topology | manufacturer | https://www.ti.com/lit/pdf/slvafc5 |
| SLVA157 | C. Vaucourt, TI SLVA157, Choosing Inductors and Capacitors for DC/DC Converters, 2004 | manufacturer | https://www.ti.com/lit/pdf/slva157 |
| SLVA118 | TI SLVA118A, Digital Designer's Guide to Linear Voltage Regulators | manufacturer | https://www.ti.com/lit/pdf/slva118 |
| SLYT670 | M. Xie, How to select input capacitors for a buck converter, Analog Applications Journal 2Q 2016 | manufacturer journal, not peer reviewed | https://www.ti.com/lit/pdf/slyt670 |
| SLTA055 | TI SLTA055, Input and Output Capacitor Selection | manufacturer | https://www.ti.com/lit/pdf/slta055 |
| SNVA489 | TI SNVA489C (AN-2162), Simple Success With Conducted EMI From DC-DC Converters | manufacturer | https://www.ti.com/lit/pdf/snva489 |
| SNVA801 | TI SNVA801, Analysis and Design of Input Filter for DC-DC Circuit | manufacturer | https://www.ti.com/lit/pdf/snva801 |
| SLUAAL8 | E. Galloway, TI SLUAAL8, voltage overshoot while hot plugging, 2023 | manufacturer | https://www.ti.com/lit/pdf/sluaal8 |
| AZZANO | Azzano, More, Puleston, Energies 2019, 12, 4048 | journal | https://mdpi.com/1996-1073/12/21/4048 |
| ALDHAHERI | Aldhaheri, Etemadi, Energies 2017, 10(4), 470 (sections 1 and 2 read) | journal | https://doi.org/10.3390/en10040470 |

## Looked for and not readable

- An open, peer-reviewed measurement of how much capacitance MLCCs lose at DC voltage. Use the
  maker's curve for the exact part.
- The inductance of a cable per metre: SLUAAL8 gives none. Measure it, or state it as assumed.
