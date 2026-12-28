---
name: sensor-adc
description: Design and check the measuring part of a PCB: ADC resolution and real bits, sampling time for a source resistance, clock jitter, oversampling, anti-alias filter, thermistor (NTC) and RTD circuits, resistor noise, and a complete error budget. Calculators and rules, each with the page of its standard, journal or manufacturer note. Use when a board reads a sensor, thermistor, PT100, load cell, current shunt or battery voltage with an ADC, or for "pembacaan tidak stabil", "ADC noise", "suhu meleset", "hitung pembagi tegangan ADC", "akurasi sensor", "butuh berapa bit", drift, offset, aliasing, crosstalk between channels. Read-only for the PCB. Estimates, not a calibration.
---

# Sensor and ADC design

A 12-bit converter seldom gives 12 good bits. The source resistance, the
reference, the noise and the sensor itself each take their part. This skill
gives each a number, adds them up, and says where every number comes from.

## Guardrails

- **No number without a page.** Every formula and limit here is in
  [sensor-method](references/sensor-method.md) with its source. If you need one that is not
  there, take it from the part's datasheet and cite the page, or say that you
  have no source. Forum advice and memory do not count.
- **The part's own datasheet wins** over any general rule here.
- **Keep the source's kind visible.** A journal result, a law, a book and a
  manufacturer's note about its own chip are not the same evidence.
- **Ask for missing inputs; do not guess them.** Mark an assumed one as assumed.
- Read-only for the PCB. Give the change as an instruction.

## Workflow

### 1. Collect the inputs

What is measured, its range, and the **error the user can accept**: without it no
answer is right or wrong. From datasheets: sensor output and tolerance, ADC
bits, sampling capacitor and switch resistance, reference tolerance and drift,
resistor tolerance. From the circuit: source resistance at the ADC pin, filter
capacitor, sample rate, sampling time set in the firmware.

### 2. Calculate

~~~bash
C=~/.claude/skills/sensor-adc/scripts/sns_calc.py
python3 $C adc        --vref 3.3 --bits 12 --sensor 1.0 --snr 62       # steps used, real bits
python3 $C settle     --bits 12 --rs 10k --radc 1k --cap 5p --time 1u  # sampling time
python3 $C ntc        --r25 10k --beta 3950 --rs 10k --vdd 3.3 --temp 60 --theta 500 --need 0.2
python3 $C rtd        --code 4194304 --bits 23 --rref 1.6k             # ratiometric PT100
python3 $C alias      --fsig 100 --fc 1k --fs 20k --order 2 --bits 12  # filter in front
python3 $C oversample --bits 12 --want 14 --fsig 10 --noise 1.2        # noise in LSB
python3 $C jitter     --bits 12 --khz 100 --time 1n
python3 $C thermal    --ohm 100k --bw 10k --lsb 806u                   # resistor noise
python3 $C budget     --term 0.5:rect --term 0.1:rect --term 0.05:std --need 1  # all errors, one unit
python3 ~/.claude/skills/sensor-adc/tests/selfcheck.py   # verify the calculator itself
~~~

Exit 1 means that a sourced or given limit is broken; the line with `!` says
which. Exit 2 means that the input makes no sense. Each answer ends with its
source: carry it into your reply.

Give all `budget` terms in the unit of the result, for example degrees. Datasheet
limits are `rect`; a measured scatter is `std`.

### 3. Check the schematic and the layout

Walk through the tables in [sensor-method](references/sensor-method.md):
reference, source resistance, self-heating, digital tracks near the input.

### 4. Report

The budget first: total error against the wanted one, and the largest term. Then
one action for that term. Improving a small term changes nothing.

### 5. Measure on the first board

The input shorted (offset and noise in codes), a known voltage at two points,
the sensor at a known temperature, and the same with radio and motors running.

## Symptom table

| Symptom | Look first at |
|---|---|
| Value depends on the channel read before | `settle`: sampling time too short for the source |
| Last digits jump | reference ripple, `thermal`, digital tracks at the input |
| Averaging does not help | `oversample`: no noise on the last bit, or the error is an offset |
| Warm sensor reads too high, more at a higher supply | `ntc --theta`: self-heating |
| Slow wave that is not there | `alias` |
| Steady error on an ESP32 | the chip's own ADC error, see the table |

## Reference map

| Topic | File |
|---|---|
| Rules, formulas, sources with links, errors found in the sources | references/sensor-method.md |
| Calculator | scripts/sns_calc.py |

## What this does not prove

- Accuracy. That takes a calibration against a known standard.
- The behaviour of the sensor's mounting: air, glue and cable often decide more
  than the circuit.
- Linearity errors of the ADC, unless you put them into `budget`.
