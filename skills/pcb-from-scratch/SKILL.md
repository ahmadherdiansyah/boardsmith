---
name: pcb-from-scratch
description: >-
  Design a new PCB from an idea to an order-ready package: requirements,
  architecture, power budget, pin map, parts, schematic, layout preparation,
  hand routing, checks and release, with user approval at four gates and a
  project record that another session can continue. Never autoroutes. Use when
  asked to design or build a board from zero, "buat PCB untuk ...", "rancang
  PCB dari nol", "dari ide sampai Gerber", "bikin board baru", "lanjutkan
  desain PCB", or when a project folder holds a design.toml from this skill. Also for "doctor" or "cek kesiapan skill": whether this computer has what the PCB skills need.
  KiCad by default, EasyEDA Pro on request. For reviewing an existing board use
  pcb-judge; for changing a released one use eco-change.
argument-hint: "[what the board does | project folder]"
---

# PCB from scratch

This skill owns the order of work, the early stages and the approvals. Other
skills do the calculating and reviewing; call them where the table says so.

## Rules

- **Never autoroute.** No tool may choose a copper path, whoever is routing,
  however late it is, and even if another skill recommends it. That covers:
  - the KiCad connector's `autoroute`, `export_dsn`, `import_ses`, and
    Freerouting in any form;
  - text-to-cad's `route(b, plan)`, whose docs say it is "no autorouter"; it
    finds its own path, so it is one here;
  - EasyEDA's auto routing;
  - a path-finding script of your own.

  If hand routing does not fit the deadline, say so and offer a smaller scope
  or a later date.
- **Stop at the gates.** After stages 2, 4, 5 and 7, show the result, ask, and
  wait. "Saya buru-buru" shortens the summary, not the gate.
- **No number without a source.** Take it from a datasheet page, a measurement
  or a calculation. Otherwise leave `source` empty and call it unverified in
  the reply too.
- **Project rules win.** If the project's CLAUDE.md or AGENTS.md says layout belongs to the
  user, stages 5 to 7 produce instructions, not edits to the board file.
- **A tool's "success" is not proof.** Judge by KiCad's ERC, netlist, DRC and a
  picture you have looked at.
- **Never place the order.** The user does that.

## Is this computer ready

`python3 ~/.claude/skills/pcb-from-scratch/scripts/doctor.py` ("doctor", "cek kesiapan skill") lists the programs
found and, for each skill, ready, partly or not ready with the fix; `--test` also runs the self-checks. Run it before
the first project on a computer, and when a skill's tool fails. Tell the user what is missing before planning a check
that needs it. Installing a program is the user's decision.

## Start or resume

~~~bash
F=~/.claude/skills/pcb-from-scratch/scripts/pcbflow.py
python3 $F init PROJECT_DIR      # new project: creates design.toml
python3 $F status PROJECT_DIR    # existing project: shows where to continue
~~~

`design.toml` is the project's memory: requirements, power tree, pin map,
decisions and approvals. Update it as you go. Record an approval with its date
and the user's own words. When something already approved changes, clear that
approval, say why, and ask again. If `status` prints HOLD, fix that first. STALE means the
board changed after a report or order file was made: make it again, and after
stage 7 clear that approval and ask again. Set `board` under `[project]` once the
board file exists.

To let the user follow along in a browser, offer pcb-dashboard. It only shows; approvals
stay in the conversation.

## Stages

| # | Stage | Finished when | Use | Gate |
|---|---|---|---|---|
| 1 | Requirements | `[requirements]` is filled, or the open items are named | [front-end](references/front-end.md) | |
| 2 | Architecture | block diagram, power budget and pin map exist; `pcbflow.py power` exits 0 | [front-end](references/front-end.md), datasheet-db; power-supply-design; battery-design if there is a cell; rf-design for a link budget | **yes** |
| 3 | Parts | every part has an MPN, a datasheet, checked stock and a verified footprint. Look in datasheet-db first (`dsdb.py show`, `search`); call a value unsourced only after that | part-judge, datasheet-db, kicad-happy:lcsc | |
| 4 | Schematic | ERC has 0 errors, schematic-review has no open high finding, the netlist matches the pin map, and the drawing is readable | [connector](references/kicad-connector.md); for EasyEDA easyeda-wired-schematic and [easyeda](references/easyeda.md); schematic-review; power-supply-design, emc-esd for every connector; rf-design, sensor-adc, motor-load-drive, battery-design, audio-design for the blocks that the board has | **yes** |
| 5 | Layout preparation | stackup, rules, outline and draft placement are done, and the board's nets match the schematic | stackup-impedance, thermal-design, mechanical-fit, [connector](references/kicad-connector.md) | **yes**, and choose who routes |
| 6 | Routing | nothing unconnected, DRC has 0 errors | [manual routing](references/manual-routing.md) | |
| 7 | Checks | every `[check.*]` in design.toml has a result, and every finding is fixed or accepted by the user | pcb-judge, kipi, thermal-design, emc-esd, audio-design if there is sound, mechanical-fit, dft-testability | **yes** |
| 8 | Release | the package is exported from the checked board and its files were opened | [connector](references/kicad-connector.md) or [easyeda](references/easyeda.md), kicad-happy:jlcpcb, hardware-docs, board-bringup | |

If a listed skill is missing, do that check by hand and say it was by hand.

**Stage 7 has five checks: pcb_judge, kipi, thermal, mechanical, test_access.**
Write what came out into `result` right after running each one. `status` prints
HOLD while one is empty.

- A check that cannot matter on this board gets `skipped = "why; told the user DATE"`.
  Say it in the stage 7 message too, not only in the file.
- Lack of time, or a tool that is awkward to start, is not a reason to skip. Say
  the check is still open and leave stage 7 undone.
- When copper, a part or a height changes, clear the results it touches and run
  those checks again.

At stage 5, ask who routes: the user, you (`claude` in
design.toml, whichever agent you are), or a split by net. Recommend the
user for RF, switching regulators and high-speed pairs. Set `router` to match.

## At a gate

Keep it short enough to read on a phone:

1. What was decided, and the two or three choices that would be costly to change.
2. What is unverified or tight, with the number. At stage 7, all five checks by
   name, with result or skip reason.
3. The picture: block diagram, schematic, placement or board.
4. One question that asks for the approval.

## Before the release

~~~bash
python3 $F status PROJECT_DIR && python3 $F audit PROJECT_DIR
~~~

Then follow "Release" in [connector](references/kicad-connector.md), or step 9 of
[easyeda](references/easyeda.md). Zones that
are not filled in the saved file export as **missing copper with no warning**.
If a DFM report comes back from the fab, use dfm-report-review.
