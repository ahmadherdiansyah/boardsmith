# Sensor and ADC: rules, formulas and sources

Citations: `[KEY pN]` is page N of the PDF, counted from its first page. Keys and links are in the
Sources table. Only pages that were really read are cited. A line without a key is plain physics or
arithmetic and says so.

## Converter

| Rule | Source |
|---|---|
| Ripple on the reference goes straight into the result: 40 mV on 3.3 V is many steps of a 12-bit ADC | [AN2834 p14] |
| Use the whole range: match the reference or the gain to the sensor | [AN2834 p25] |
| The source must charge the sampling capacitor within the sampling time | [AN2834 p17] [AN2834 p29] |
| Without a buffer a large source resistance costs bits: 12.05 at 10 ksps, 8.00 at 500 ksps in TI's test | [SBAA256 p3] |
| Keep digital tracks away from analog ones; do not cross them on neighbouring layers | [AN2834 p18-19] |
| Oversampling needs noise that moves the last bit, and does not repair linearity | [AVR121 p2] [AVR121 p6] |
| Real error of ESP32 ADCs after calibration: up to about 30 mV (ESP32), 50 mV near full scale (C3), 10 mV (C6), 15 mV (P4) | [ESPADC] |

## Filter

| Rule | Source |
|---|---|
| A simulated 10 kHz fourth-order filter lost 1 LSB of 12 bits already at 1.04 kHz, 4 LSB at 2.11 kHz | [SLYT626 p2] |
| Op-amp gain bandwidth at least 100 x Q x gain x fc | [SLYT626 p3] |
| Second order: Butterworth Q 0.707, Bessel Q 0.577 with a frequency factor of 1.274 | [SLOA049 p6-8] |
| A filter of 2 to 5 x its corner, or more, as sample rate (ST); more than 10 x (TI's example) | [AN2834 p23] [SLYT626 p3] |

## Thermistor and RTD

| Rule | Source |
|---|---|
| An NTC warms itself. In one study the error grew to about 10 C at 12 V and stayed below 1 C at 1.8 and 3.3 V | [SLYT774 p5] |
| A larger series resistor lowers the self-heating, and the slope too | [SLYT774 p3] |
| Theta of the study's NTC: 0.5 C per mW. Take yours from its datasheet | [SLYT774 p4] |
| RTD: use one reference resistor for current and ADC (ratiometric), so the current's error cancels | [SBAA275 p5] |
| Four wires remove the cable's resistance, three wires nearly, two do not | [SBAA275 p4] |
| An RTD warms itself too: small current | [SBAA275 p7] |

## Error budget

| Rule | Source |
|---|---|
| A limit without more information: standard uncertainty = limit/sqrt(3) | [TN1297 p8-9] |
| Independent terms combine as the root of the sum of squares | [TN1297 p8-9] |
| Twice the result covers about 95 % | [TN1297 p10] |

## Formulas

| Command | Formula | Source |
|---|---|---|
| adc | LSB = Vref/2^N; SNR = 6.02 N + 1.76 dB | [AN2834 p9] [SLAA013 p15] |
| settle | t = ln(2^N/error in LSB) x (Rs + Radc) x C | [SBAA256 p2] [AN2834 p17] |
| jitter | t = 1/(f pi 2^(N+1)) | [SLAA013 p13] |
| oversample | 4^n samples for n bits | [AVR121 p3] |
| alias | Butterworth: 10 log(1 + (f/fc)^(2 order)) | definition of the filter |
| ntc | R = R25 exp(B (1/T - 1/298.15)); P = R (V/(R + Rs))^2; heating = P theta | [SLYT774 p2-4] |
| rtd | R = code x Rref/2^bits | [SBAA275 p5] |
| thermal | sqrt(4 k T R B) | Johnson noise, k from [CODATA] |

## Sources

| Key | Source | Kind | Link |
|---|---|---|---|
| SLAA013 | TI SLAA013, Understanding Data Converters | manufacturer | https://www.ti.com/lit/pdf/slaa013 |
| AN2834 | ST AN2834 rev 10, How to optimize the ADC accuracy in STM32 MCUs | manufacturer | https://www.st.com/resource/en/application_note/an2834-how-to-optimize-the-adc-accuracy-in-the-stm32-mcus-stmicroelectronics.pdf |
| SBAA256 | TI SBAA256B, Driving a SAR ADC Directly Without a Front-End Buffer | manufacturer | https://www.ti.com/lit/pdf/sbaa256 |
| AVR121 | Atmel AVR121, Enhancing ADC resolution by oversampling, 2005 | manufacturer | https://ww1.microchip.com/downloads/en/AppNotes/doc8003.pdf |
| SLYT626 | B. Baker, Designing an anti-aliasing filter for ADCs, Analog Applications Journal, 2015 | manufacturer journal, not peer reviewed | https://www.ti.com/lit/pdf/slyt626 |
| SLOA049 | TI SLOA049D, Active Low-Pass Filter Design | manufacturer | https://www.ti.com/lit/pdf/sloa049 |
| SBAA275 | TI SBAA275A, A Basic Guide to RTD Measurements | manufacturer | https://www.ti.com/lit/pdf/sbaa275 |
| SLYT774 | H. Ebrahimi-Darkhaneh, Measurement error caused by self-heating in NTC and PTC thermistors, Analog Design Journal 3Q 2019 | manufacturer journal, not peer reviewed | https://www.ti.com/lit/pdf/slyt774 |
| TN1297 | NIST TN 1297, Guidelines for Evaluating and Expressing Uncertainty, 1994 | government standard guide | https://nvlpubs.nist.gov/nistpubs/Legacy/TN/nbstechnicalnote1297.pdf |
| CODATA | Boltzmann constant, exact value | standard | https://physics.nist.gov/cgi-bin/cuu/Value?k |
| ESPADC | Espressif developer blog on ADC error, 26 August 2025 | manufacturer, web | https://developer.espressif.com/blog/2025/08/adc-performance/ |

## Looked for and not readable

- Analog Devices MT-001, MT-007, MT-047 and AN-88: timed out. The same facts come from TI and NIST here.
