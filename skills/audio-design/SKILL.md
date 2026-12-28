---
name: audio-design
description: >-
  Design and check the audio part of a PCB: speaker amplifier (class D, class
  AB), LC or ferrite output filter, microphone preamplifier and bias, coupling
  capacitors, I2S and master clocks, jitter, pop noise, grounding, and keeping
  a nearby transmitter out of the audio. Calculators and layout rules, each
  with the page of its journal, book, standard or manufacturer note. Use when
  a board has a speaker, headphone, microphone, codec, DAC, I2S or audio
  amplifier, or for "cek audio", "speaker kresek", "suara dengung", "noise di
  mic", "suara pecah", "filter class D", "kapasitor kopling", hum, hiss, buzz,
  click, pop, distortion, or a buzz that follows the transmitter (TDMA, GSM,
  PTT, LoRa). Read-only for the PCB. Estimates, not a listening test.
argument-hint: "[audio block, part or symptom]"
---

# Audio design

Most audio faults on a small board come from four places: the switching speaker
output, the first microphone stage, the clocks, and the shared ground. This
skill puts numbers on each, and says where every number comes from.

## Guardrails

- **No number without a page.** Every formula and limit here is in
  [audio-method](references/audio-method.md) with its source. If you need one
  that is not there, take it from the part's datasheet and cite the page, or
  say that you have no source. Forum advice and memory do not count.
- **The part's own datasheet wins** over any general rule here.
- **Keep the source's kind visible.** A journal result, a standard and a
  manufacturer's note about its own chip are not the same evidence.
- Read-only for the PCB. Give the change as an instruction.
- Never call a board quiet or hi-fi from these checks. That takes a measurement.

## Workflow

### 1. Write down the audio chain

From the schematic: source, clocks, converter, amplifier, filter, speaker or
microphone. For each part get from its datasheet the supply, load, gain,
input resistance, and output power **at 1 % distortion** (the 10 % figure is
louder and already distorted). Ask for what is missing: speaker impedance and
wire length, loudest sound at the microphone, lowest wanted frequency, and
every transmitter in the product with its frequency.

### 2. Calculate

~~~bash
A=~/.claude/skills/audio-design/scripts/audio_calc.py
python3 $A speaker  --ohm 8 --vdd 5 --length 40 --width 0.5        # current, loss in the tracks
python3 $A filter   --ohm 4 --fc 40k --vdd 12 --fsw 400k           # coil, capacitor, idle ripple
python3 $A filter   --ohm 8 --l 10u --cap 0.68u                    # does this filter peak with this speaker?
python3 $A coupling --ohm 10k --low 20 --droop 0.5                 # size a coupling capacitor
python3 $A coupling --ohm 2.5k --low 20 --cap 4.7u --dielectric x7r
python3 $A mic      --sens -38 --spl 100 --target 1 --snr 63       # level, gain, slew rate, own noise
python3 $A clock    --fs 48000 --bits 32 --part max98357 --jitter 500p
python3 $A pickup   --mm 50 --mhz 433                              # is this track an antenna?
python3 ~/.claude/skills/audio-design/tests/selfcheck.py           # verify the calculator itself
~~~

Exit 1 means that a sourced limit is broken; the line with `!` says which.
Each answer ends with its source: carry it into your reply.

### 3. Check the schematic and the layout

Walk through the tables in [audio-method](references/audio-method.md): speaker
output, microphone and line input, clocks, ground and shields, radio pickup,
pop. For a finished layout run pcb-judge as well. Its rules A01 to A04 measure
the speaker and microphone tracks; give it the real net names in `audio` in a
rules file when the report says that no audio net matched.

### 4. Report

For each block: the number, the limit, the source with its page, and one
action. List apart what has no source, what needs the datasheet, and what only
a measurement can answer.

### 5. Measure on the first board

Frequency response with the real speaker, distortion at 1 kHz at the rated
power, noise with the input shorted, the pop at power up and power down, and
all of them again **while the transmitter keys on and off**.

## Symptom table

| Symptom | Look first at | Section |
|---|---|---|
| Buzz that follows the transmitter | track length to the first amplifier, RF filter at its input pin, cable shield | Radio pickup, Ground |
| Weak or distorted bass | coupling capacitor: corner too high, or X7R near its corner | Coupling |
| Harsh treble, or an amplifier that trips | LC filter that peaks with this speaker, coil near saturation | Speaker output |
| Pop at power up, or on mute | unequal input networks, capacitors that did not discharge | Pop |
| No sound, or loud noise, from an I2S part | clock ratio or sample rate that the part does not take | Clocks |
| Hiss | microphone's own noise against the first stage | Microphone |
| Radio goes deaf when sound plays | unfiltered class D output and its cable | Speaker output |

## Reference map

| Topic | File |
|---|---|
| Formulas, layout tables, sources with links, errors found in the sources | references/audio-method.md |
| Calculator | scripts/audio_calc.py |

## What this does not prove

- How it sounds. No model of the speaker, its box or the room is used.
- That the board passes EMC, or that a transmitter stays out of the audio.
- Distortion of a given capacitor or coil: the sources measured their own parts.
