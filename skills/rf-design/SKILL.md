---
name: rf-design
description: Design and check the radio part of a PCB: link budget and range, noise figure and IP3 of a receiver chain, low-pass filter values (Butterworth, Chebyshev), L matching networks, VSWR, antenna lengths, and radiated power against a field limit. Calculators and rules, each with the page of its standard, open textbook or manufacturer note. Use when a board has a radio, antenna, LNA, SAW filter, LoRa, BLE, Wi-Fi, GPS, ADS-B or VHF/UHF part, or for "berapa jauh jangkauannya", "sinyal lemah", "matching antena", "hitung filter RF", "receiver tuli", "antena pendek", link budget, sensitivity, return loss, harmonics. Read-only for the PCB. For track impedance use stackup-impedance, for the RF layout pcb-judge.
---

# RF design

A radio is a budget: power out, losses on the way, noise at the far end. This
skill adds up that budget, gives first values for filters and matching, and
says where every number comes from.

## Guardrails

- **No number without a page.** Every formula and limit here is in
  [rf-method](references/rf-method.md) with its source. If you need one that is not
  there, take it from the part's datasheet and cite the page, or say that you
  have no source. Forum advice and memory do not count.
- **The part's own datasheet wins** over any general rule here.
- **Keep the source's kind visible.** A journal result, a law, a book and a
  manufacturer's note about its own chip are not the same evidence.
- **Ask for missing inputs; do not guess them.** Mark an assumed one as assumed.
- Read-only for the PCB. Give the change as an instruction.
- Transmitting needs a permitted band and power in the user's country. This skill
  does not give legal advice: name the limit's source, or say it is not known.

## Workflow

### 1. Collect the inputs

Frequency, bandwidth and modulation. From datasheets: transmit power,
sensitivity **at the data rate in use**, gain, noise figure and IP3 of every
stage, insertion loss of filters and switches. From the product: distance,
antenna height, antenna type, the metal and the case around it.

### 2. Calculate

~~~bash
C=~/.claude/skills/rf-design/scripts/rf_calc.py
python3 $C link      --mhz 868 --m 500 --tx 14 --sens -110 --gt 2 --gr 2  # free space
python3 $C ground    --mhz 868 --m 2000 --ht 2 --hr 1.5 --tx 14 --sens -110  # close to the ground
python3 $C noise     --stage -1:1 --stage 18:0.8 --stage -3:3 --stage 15:3 --bw 2M  # gain:noise figure
python3 $C intercept --stage 18:30 --stage -3:60 --stage 15:25           # gain:output IP3
python3 $C filter    --n 5 --mhz 1300 --ripple 0.1 --at 2180 --need 25   # low-pass values
python3 $C match     --rs 50 --rl 200 --mhz 1090                         # L network
python3 $C mismatch  --rl 12                                             # return loss to VSWR
python3 $C antenna   --mhz 868 --mm 40                                   # lengths, short whip
python3 $C field     --mhz 1736 --eirp -45 --limit 54                    # EIRP to dBuV/m at 3 m
python3 ~/.claude/skills/rf-design/tests/selfcheck.py   # verify the calculator itself
~~~

Exit 1 means that a sourced or given limit is broken; the line with `!` says
which. Exit 2 means that the input makes no sense. Each answer ends with its
source: carry it into your reply.

A passive part goes into `noise` as minus its loss, and its loss again: a 3 dB
filter is `-3:3`. The order matters: write the stages from the antenna inwards.

### 3. Check the schematic and the layout

Walk through the tables in [rf-method](references/rf-method.md): what stands in
front of the first amplifier, the parts for matching, the antenna's space. Then
run pcb-judge for the RF rules and stackup-impedance for the 50 ohm tracks.

### 4. Report

Margin in dB, the assumptions behind it (free space or ground, antenna gain),
the source of each limit, and one action per finding.

### 5. Measure on the first board

Return loss at the antenna connector with a calibrated VNA, sensitivity with an
attenuator, harmonics on a spectrum analyser, and the real range outdoors.
Leave places for a pi network in front of the antenna: the calculated values
are only a start.

## Symptom table

| Symptom | Look first at |
|---|---|
| Range far below the calculation | `ground` instead of `link`, antenna near metal, `mismatch` |
| Receiver deaf | loss in front of the first amplifier (`noise`), then own interference (emc-esd) |
| Deaf only near a strong transmitter | `intercept`, a filter in front |
| Harmonics too strong | `filter`; remember that real coils resonate |
| Antenna too low in frequency | too long, or loaded by the case; see the length table |

## Reference map

| Topic | File |
|---|---|
| Rules, formulas, sources with links, errors found in the sources | references/rf-method.md |
| Calculator | scripts/rf_calc.py |

## What this does not prove

- Range in a building or a city: obstacles add loss that no formula here covers.
- The behaviour of real coils, capacitors, pads and tracks: simulate, then measure.
- That a transmitter may be used, or that it passes its test.
- The gain of an antenna: it is an input here.
