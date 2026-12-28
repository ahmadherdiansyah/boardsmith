---
name: pcb-judge
description: >-
  Judge a PCB layout before fabrication (KiCad .kicad_pcb; EasyEDA Pro
  .eprj3/.epro2/.epcb2/.epro/.epcb/.eprj; EasyEDA Standard .json): placement, RF paths,
  power blocks, return paths, high-speed routing and manufacturability, with
  severity-ranked, evidence-backed findings and PDF/MD/JSON/SVG reports. Use
  when asked to judge, audit or review a PCB, "cek tata letak PCB", "apakah
  RF-nya benar", "cek blok power", "cek jalur sinyal", "siap fab atau belum",
  "kenapa board ini tidak stabil", before ordering from JLCPCB/PCBWay, or after
  a schematic-to-PCB change. Read-only: never moves, routes, refills or saves.
argument-hint: "[board.kicad_pcb | project.eprj3 | board.epcb2 | board.epro | board.json]"
---

# PCB judge

A layout is judged on evidence, not on how tidy it looks. This skill measures
the board, checks it against the rules in references/, and reports findings with
a location, a confidence label and an action - or says plainly that the
evidence is not there.

## Non-negotiables

- **Read-only.** Never save, refill-and-save or auto-route the project PCB.
  Never run "Update PCB from Schematic". If a fix is needed, write it as a
  handoff instruction for the user.
- **Placement and routing belong to the user** unless the project profile and
  the user explicitly authorise a specific change. Reporting is the job.
- **No fabricated numbers.** Every quantitative claim comes from the tool
  output, the datasheet, the project design database or a named test. If none
  exists, the finding is inferred or it is not made.
- **Every rule has a named basis.** `scripts/evidence.json` gives each one a
  source with page, link or DOI, or says that its number is a screening value.
  Carry that basis into the answer; never present a screening value, or this
  skill's severity, as a requirement of a standard.
- **CAD source files are not edited.** For KiCad, use kicad-cli/pcbnew or
  Konnect MCP tools; for EasyEDA Pro/Standard, parse read-only (and query
  EasyEDA-Pro CLI DRC read-only if a session is open). Never sed a
  `.kicad_pcb`, `.epcb2`, or `.json` board file.
- **Read the project profile first.** A project may add stricter rules than
  this skill; the profile owns them.

## Workflow

### 0. Establish the board and the intent

- Which file? Find the board(s) with ls or the project manifest; do not assume
  a revision. State the path and revision the judgement covers.
- Project profile: if .pcb-judge/profile.md exists at the project root, read it
  before judging. It carries local rules, board inventory, netclasses, checker
  traps and baselines. The schema is references/project-profile.example.md.
- Design intent: the project design database, README or design notes; the
  datasheets for the parts being judged. The board is the artifact, the intent
  is elsewhere - say which you used.
- If there is no profile and no design intent, say so and judge geometry only.
- Assembly variants: two parts on one spot, or parts marked not to be placed,
  mean that the BOM and the CPL differ per variant. Ask which one is ordered, and
  check that its BOM leaves the other one out.

### 1. Measure

~~~bash
# KiCad (.kicad_pcb) - run with KiCad's Python:
KPY=/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3
SKILL=~/.claude/skills/pcb-judge
$KPY $SKILL/scripts/pcb_judge.py BOARD.kicad_pcb \
    --drc --parity --json /tmp/pcb-judge.json --md /tmp/pcb-judge.md \
    --pdf /tmp/pcb-judge.pdf --svg /tmp/pcb-judge.svg

# EasyEDA Pro (.eprj3 or its folder, .epro2, .epcb2, .epro, .epcb, .eprj) and
# EasyEDA Standard (PCB .json): plain python3, no KiCad needed
python3 $SKILL/scripts/pcb_judge.py PROJECT.eprj3 --pcb "PCB1" \
    --json /tmp/pcb-judge.json --md /tmp/pcb-judge.md \
    --pdf /tmp/pcb-judge.pdf --svg /tmp/pcb-judge.svg
~~~

Both formats go through the same rules. What differs:

| | KiCad | EasyEDA |
|---|---|---|
| DRC | --drc runs kicad-cli on the file | only when EasyEDA Pro has the project open (the judge asks it with `session list`; --no-drc stops that); otherwise ask the user for the editor's DRC |
| Unrouted nets without a DRC | S15, own copper check | the same |
| Board against schematic | --parity | not available; ask the user to open Design > Import Changes |
| Old pour copper (S11) | --drc refills in memory and compares | always compared with the tracks, vias and pads |
| Courtyards (M02) | real polygons | boxes around body outlines, info only |
| Several boards in one file | one file per board | --pcb TITLE; the report names the boards it left out |

How the EasyEDA files are read: references/easyeda-format.md.

Options: --pdf path.pdf (A4 PDF report with embedded SVG overlay; uses headless
Chrome/Chromium when installed with a zero-dependency PDF fallback),
--expect-size WxH, --expect-layers N, --current NET=A (repeatable; the exact
net name from the board, quoted: --current 'Net-(JP1-A)=1.5'; a named net counts
as a rail even when no pattern matches it), --parity (KiCad: values, footprints
and pad nets against the .kicad_sch beside the board),
--thermal REF=P[:theta_JC[:dT]] (repeatable, needs datasheet values),
--voltage NET=V (repeatable, enables V01 IPC-2221B spacing), --design-db
path.json (semantic ref/net cross-check; auto-detected only when a DB variant
names the board), --waive waivers.json, --fail-on critical,high and
--fail-on-new (exit 2 as a gate), --baseline old.json, --no-drc, --rules
rules.json for project patterns/thresholds.

Files behind those options:

- scripts/rules.default.json: every threshold and net-name pattern the judge
  uses. A project --rules file is deep-merged over it, so it only needs the keys
  it changes (e.g. {"rf": {...}}). Read the default before writing one.
- scripts/evidence.json: the basis of every rule (file, sourced, principle or
  screening), its sources with page and link, and how each source was read.
- references/waivers.example.json: waiver format for --waive. Waive by rule +
  net/ref, or by the exact finding id (F-...); always a reason, ideally an
  expiry.
- scripts/easyeda_loader.py: the read-only EasyEDA Pro/Standard parser that
  pcb_judge.py imports; not run on its own.

Write reports to /tmp or a project analysis folder the user names; do not
scatter files next to the board.

### 1b. Read what was not judged

Every report has a "Not judged" list (`coverage` in the JSON, a "not judged:"
line with --quiet). A domain listed there was skipped, usually because no net
name matched a pattern. It has not passed.

| "Not judged" says | Do this |
|---|---|
| RF paths / Power rails / High-speed: no net matched | Find the real net names (connector and module pins), put them in a rules.json (`rf.patterns`, `power.patterns`, `signal.high_speed_patterns`), run again |
| Audio: no net matched | Only when the board has a speaker, microphone or line input: name its nets in `audio.speaker_patterns` and `audio.input_patterns`, run again |
| Ampacity: no current given | Take currents from the datasheets, pass --current NET=A, run again |
| Impedance: no stackup, or no Er in it | Ask for the fab's stackup; make no impedance claim |
| Impedance: Zdiff not computed for a pair | The gap is outside the formula's range; use the fab's calculator |
| ESD order: no chip on the protected net itself | Compare the two distances by hand on the layout |
| Planes: zones saved without a fill (S11) | Ask the user to refill (B in KiCad, rebuild the pours in EasyEDA) and save; plane rules were skipped |
| Settings in your rules file | A setting there is no longer read, or misspelt: compare with rules.default.json and tell the user |
| DRC not run | Run --drc, or say that no DRC was run. The row still gives the open nets by the judge's own copper check (S15); it finds no shorts and no clearance errors |
| Schematic parity | Run --parity; if the schematic is missing or unreadable, say that values and nets were not compared |

What is still not judged after the second run goes into the report, one line each.

### 2. Triage in this order

1. **DRC (authoritative):** shorts, clearance, edge, hole, unconnected. Do not
   second-guess them with this script's heuristics. Subtract a known baseline
   with --baseline and judge the delta. Each D-* finding quotes its worst item
   first. Counts can differ a little between runs of kicad-cli on a board with
   many violations.
   **Board and schematic disagree** (--parity) comes next: a pad net or a value
   that differs builds the wrong board even when DRC is clean. Check in both
   files which side is right before naming a fix.
2. **Critical/high from the judge:** power necking, no RF reference plane, copper
   the fab cannot make, a heat estimate far over the limit.
3. **Medium:** return vias, parallel runs, skew, reference changes, too few vias for
   the current, open vias in pads. Take *sourced* findings before *screening* ones.
4. **Low/info:** silk, courtyards, parked parts, netclass necking, thermal relief,
   placement spans, and questions the file cannot answer.

### 3. Judge each domain

Read the matching reference before writing a verdict:

| Domain | Reference | Rule IDs |
|---|---|---|
| RF paths, antenna, matching, PA output (set rf.max_freq_mhz) | references/rules-rf.md | R01-R12 |
| Power blocks, decoupling, ampacity, planes | references/rules-power.md | P01-P10, V01 |
| Signal integrity, return paths, clocks, USB | references/rules-signal.md | G01-G14 |
| Placement: net span, thermal separation, keepout, TP access | references/rules-placement.md | PL02-PL05 |
| Fabrication, edge, vias, silk, courtyards | references/rules-manufacturing.md | S01-S15, M01-M11 |
| High-speed: stackup, impedance, loss, PDN, materials | references/rules-highspeed.md | G06, G11-G14 + solver |
| Physics: Z0/Zdiff, via stub, thermal budget | references/physics-sources.md | R08, G07, G08, P05, P08 |
| Crystal, ESD/TVS placement | references/rules-crystal-esd.md | C01-C03, E01-E03 |
| Design-database drift (refs, nets) | built into the judge | DB01-DB04 |
| Audio: speaker outputs, microphone and line inputs | the audio-design skill (its audio-method page) | A01-A04 |
| Analog/mixed-signal: op-amps, ADC/DAC, bypass, stray C | references/rules-analog-mixed.md | P03 + bench |
| DFM, DFT, assembly data, handoff | references/rules-dfm-assembly.md | S/M + fab DFM |
| Every rule ID, threshold and basis | references/rule-index.md | all |
| EasyEDA files: units, pours, layers, limits | references/easyeda-format.md | S11, M02 |
| Local rules, inventory, checker traps | the project profile | - |

Read rules-highspeed.md whenever the board carries a controlled-impedance
interface (USB, Ethernet, DDR, MIPI, SerDes) or the question is about stackup,
impedance, loss, crosstalk in dB, or PDN. Read rules-analog-mixed.md when the
board has op-amps, ADCs/DACs, references, sensors or audio. Read
rules-dfm-assembly.md when the question is whether the board can be built,
tested, assembled or handed off.

The rule files distill the source library and cite it by page (HS / TUT / DC / TI / HH / BAC / UoT / KICAD / ALT); the bibliography is references/sources.md. Quote the page
when you use a number, and keep the source's caveat.

### 4. Verify before escalating

- **Currents and voltages:** from the datasheet or the project design database.
  --current assumes a value; say so.
- **RF levels and impedance:** datasheet/module data. The script measures
  geometry, not S-parameters.
- **Plane reference:** S11 means the file was saved without zone fills and the
  plane rules were skipped, or that the saved copper is out of date (KiCad: runs
  with --drc; EasyEDA: always checked). Then the plane numbers describe the old
  fill.
- **Assumed inputs:** a finding that says "assumed" (2500 MHz, a bit rate from the
  net name, 60 C) used a default. Get the real value and run again.
- **Name-based findings** (confidence inferred): the net really is what its name
  suggests. Check the schematic pin before calling it a defect.
- **M05, M06, M08, M09, S09:** intent decides. M08 assumes the pan head that fits
  the hole; edge pads may be a deliberate castellation or edge connector. Solid copper is right for RF grounds and
  high-current pins, and via-in-pad is fine when the fab order says filled and
  capped. Ask, or word it as a question.
- **Netclass width:** it is a default, not a DRC minimum. A short neck at a pad
  is normal; a long narrow run is not.
- **Reference-library numbers:** a paper's result is evidence about its own
  test vehicle. Quote it as guidance with its page, then escalate to a solver
  or a measurement for this board.

### 5. Cross-check the project contracts

Run the project's own read-only checkers (netlist/PCB consistency, polarity,
stack) and check which board each one loads. The project profile should list
the traps - for example a symlink that points at a historical revision.

~~~bash
python3 path/to/project/check_netlist_integrity.py
~~~

A checker that exits 1 on a pre-existing baseline is not a regression; diff
against the project baseline before claiming one. If the project has no
profile, ask which checker applies rather than guessing.

### 6. Regression and gate

The skill carries its own fixtures. Before changing or adding a rule, add a
board that must fire and one that must stay quiet to tests/rule_cases.py, watch
it fail, then change the rule. Every KiCad case is also converted to three EasyEDA
formats and must give the same rules, unless the format cannot hold the fact. A
new rule needs an entry in
scripts/evidence.json and a row in references/rule-index.md:

~~~bash
$KPY $SKILL/tests/run_selfcheck.py
~~~

For CI, fail on new findings against a project baseline:

~~~bash
$KPY $SKILL/scripts/pcb_judge.py BOARD.kicad_pcb \
    --no-drc --quiet \
    --baseline path/to/project-baseline.json \
    --fail-on critical,high --fail-on-new
~~~

Exit codes: 0 = clean or fully waived, 2 = active findings at the requested
severity, 1 = usage/analysis error. Waivers and baselines are project data:
give every waiver a reason and, where possible, an expiry.

### 7. Report

Reply in the user's language. Structure:

~~~markdown
# PCB judgement - <board> (<revision>)
Verdict: <n critical, n high, ...> | DRC: n violations, n unconnected

## Must fix before fab
1. [R03] <finding> - net X, layer Y, (x, y) - evidence - action

## Should fix
...

## Investigate (needs datasheet / bench)
...

## Observations
...

## Measurements
- board, stackup, netclasses, power table, RF table, GND coverage

## Not judged
- <each remaining line of the "Not judged" list> - what is needed to judge it

## Not verified
- RF performance, EMC, thermal, assembly clearance
~~~

Every row needs: rule ID, severity, confidence, net/refdes/layer, coordinate,
the measured number, its basis when that is a screening value, and the concrete
action. "Not judged" is always present; write
"none" when it is empty. End with what the user must do
themselves (the handoff), never with "I fixed it".

## Related skills

schematic-review (the circuit itself), part-judge (component choice), stackup-impedance (Z0 and stackup design),
kipi (IR drop and PDN), thermal-design, audio-design (speaker, microphone, clocks), power-supply-design,
rf-design, battery-design, emc-esd, sensor-adc, motor-load-drive (the numbers of each block), dft-testability (test access) and
dfm-report-review (the fab's DFM answer). Hand a finding to the one that owns
the deeper analysis instead of stretching this judge.

## Severity and confidence

| Severity | Meaning |
|---|---|
| critical | Electrically unsafe or unmanufacturable: short, clearance, copper at edge, open connection |
| high | Likely functional, reliability or fabrication failure: no RF reference, power necking, tracks under the fab minimum |
| medium | Risk under corner cases: missing return via, parallel runs, pair skew, reference change, open via in pad |
| low | Hygiene: courtyard overlap, parked parts, thermal relief |
| info | Measurement, observation or question |

The ranking is this skill's own. No standard assigns these severities.

Confidence says how the fact was found: measured (geometry/DRC), inferred
(name/pattern based), needs-datasheet (state the missing fact instead of
guessing). Basis says what the rule rests on:

| Basis | Say it like this |
|---|---|
| file | "Your netclass asks for 0.25 mm; this track is 0.15 mm." |
| sourced | "TI asks for a ground via within 5.08 mm (SPRAAR7J p8)." |
| principle | "ST wants no foreign signal under the crystal (AN2867 7.1); it gives no number." |
| screening | "1.5 mm is this tool's trigger, not a published limit. Check it on the board." |

## What this does not prove

- RF performance (S11, harmonics, isolation), EMC compliance, thermal margin,
  assembly fit - those need simulation, bench measurement or the fab's DFM.
- Netlist correctness. DRC does not compare against the schematic unless
  --parity is passed (KiCad only); use the
  project's netlist/PCB consistency contract.
- That the floorplan is right. PL02-PL05 are geometry screens (span, separation,
  keepout, probe access); they do not prove functional grouping,
  orientation, height or enclosure fit.
- That a "clean" report means ready to order. A clean report means the checks
  that ran found nothing at their thresholds; "Not judged" lists those that did
  not run.

## Reference library

The rule files distill these sources, with page citations and a caveat each:

| Key | Source | Kind |
|---|---|---|
| HS | Sierra Circuits, High-Speed PCB Design Guide, 2020 | vendor guide, practical |
| TUT | David L. Jones, PCB Design Tutorial, 2004 | fundamentals, dated numbers |
| DC | DesignCon 2025 Compiled Paper Proceedings | conference papers, test-vehicle specific |
| TI | Texas Instruments, High Speed PCB Layout Techniques (SLYP173) | seminar deck, analog-focused |
| HH | The Hitchhiker's Guide to PCB Design | practitioner book, process-focused |
| BAC | Bay Area Circuits, Introduction to PCB Design, 2016 | fab application note |
| UoT | University of Toronto, PCB Design/Fabrication Guide, 2006 | in-house milling only |
| KICAD | B. Groenen, Guide to basic PCB design using KiCAD, 2025 | student guide, a few layout tips |
| ALT | Altium, Guidelines for PCB Design (file_736.pdf) | vendor blog compilation |

Full table of pages used: references/sources.md. The standards, journal and
conference papers, vendor notes and fab pages behind the rules are in
scripts/evidence.json with DOI or link; the formulas are in
references/physics-sources.md. Never present a source's number as a measurement
of the user's board, and never turn a paper's result into a hard requirement
without saying so.

## Failure modes to avoid

- Judging the wrong board: a historical revision, a symlink that points
  elsewhere, or a stage placeholder with an empty outline.
- Reporting every netclass neck as a defect (noise kills trust).
- Quoting ampacity as if it were a thermal simulation.
- Treating a rule area as an all-layer keepout when it only forbids pour.
- Importing one project's facts into another; use the profile.
- Calling a domain fine because it has no findings, without checking that it was
  judged.
