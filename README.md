# boardsmith

Skills for AI coding agents to design, check and release printed circuit boards.
They work in Claude Code, Codex, Copilot, OpenCode and other agents that read
`SKILL.md` files.

Start with "design a PCB for X" and `pcb-from-scratch` guides the work from
requirements to an order-ready package, calling the other skills along the way.
Each skill also works on its own, for example to review a finished layout or
plan a first power-up.

## Principles

- **No autorouter.** Every trace is routed by hand, by you or by the agent.
- **No number without a source.** Values come from a datasheet, a calculation or
  a measurement, or are marked unverified.
- **You approve the big decisions.** `pcb-from-scratch` stops at four gates, and
  only you place the order.
- **Success messages are not proof.** Results are checked with ERC, DRC and a
  rendered image.

## Skills

| Stage | Skill | What it does |
|---|---|---|
| Design | [pcb-from-scratch](skills/pcb-from-scratch/SKILL.md) | Runs the whole flow, from idea to release |
| | [pcb-dashboard](skills/pcb-dashboard/SKILL.md) | Local web page with progress, reports and datasheet search |
| | [easyeda-pro-cli](skills/easyeda-pro-cli/SKILL.md) | Drives EasyEDA Pro from the terminal |
| | [easyeda-wired-schematic](skills/easyeda-wired-schematic/SKILL.md) | Draws readable EasyEDA schematics with real wires |
| Parts | [part-judge](skills/part-judge/SKILL.md) | Checks part choice, ratings and availability |
| | [datasheet-db](skills/datasheet-db/SKILL.md) | Searchable library of your datasheets; finds the page and checks values against it |
| Calculate | [stackup-impedance](skills/stackup-impedance/SKILL.md) | Stackup and controlled impedance |
| | [thermal-design](skills/thermal-design/SKILL.md) | Junction temperature, copper area, thermal vias |
| | [audio-design](skills/audio-design/SKILL.md) | Speaker, microphone, filter and clock numbers, each with its source |
| | [power-supply-design](skills/power-supply-design/SKILL.md) | Buck, boost, negative and linear supplies: coil, capacitors, input filter, hot plugging |
| | [rf-design](skills/rf-design/SKILL.md) | Range, noise figure, IP3, filter and matching values, antenna lengths |
| | [battery-design](skills/battery-design/SKILL.md) | Lithium cells: charging limits, protection levels, charger heat, run time |
| | [emc-esd](skills/emc-esd/SKILL.md) | Emission limits and estimates, protection diodes and where to put them |
| | [sensor-adc](skills/sensor-adc/SKILL.md) | ADC bits, sampling time, thermistor and RTD, filter, error budget |
| | [motor-load-drive](skills/motor-load-drive/SKILL.md) | Stall current, driver heat, MOSFET gate and losses, energy that comes back |
| | [kipi](skills/kipi/SKILL.md) | Power integrity with KiPI: IR drop, PDN, noise |
| Check | [schematic-review](skills/schematic-review/SKILL.md) | Reviews a schematic before layout: what an ERC cannot see, each rule with its source |
| | [pcb-judge](skills/pcb-judge/SKILL.md) | Reviews a layout before fabrication |
| | [mechanical-fit](skills/mechanical-fit/SKILL.md) | Enclosure fit and stack height |
| | [dft-testability](skills/dft-testability/SKILL.md) | Test points and test access |
| | [dfm-report-review](skills/dfm-report-review/SKILL.md) | Goes through the fab's DFM report |
| Release | [hardware-docs](skills/hardware-docs/SKILL.md) | Hardware documentation set |
| | [board-bringup](skills/board-bringup/SKILL.md) | First power-up plan |
| | [eco-change](skills/eco-change/SKILL.md) | Engineering changes after release |

## Install

Ask your agent. Paste this:

```text
Install the boardsmith skills from https://github.com/ahmadherdiansyah/boardsmith
1. Clone the repository into a folder where it can stay, or pull if it is already there.
2. Read install.py, run "python3 install.py --check", and tell me what it would change.
3. Run "python3 install.py". If it leaves a skill alone because mine is different, ask me
   before you use --replace.
4. Run "python3 ~/.claude/skills/pcb-from-scratch/scripts/doctor.py" and tell me in plain
   words which skills are ready and what is missing. Do not install anything else without asking.
```

Or do it yourself:

```bash
git clone https://github.com/ahmadherdiansyah/boardsmith.git
python3 boardsmith/install.py
```

Then start a new session of your agent. The skills go to `~/.claude/skills/`, where
they expect their own scripts, and each one is linked into `~/.agents/skills/`. So
every agent uses the same copy, and one update reaches them all.

| Agent | Finds the skills in | Tried |
|---|---|---|
| Claude Code | `~/.claude/skills` | used for all the work so far |
| Codex, OpenCode, GitHub Copilot CLI | `~/.agents/skills` | listed 17 skills (tried before the last seven of the 24); no board designed with it yet |
| Gemini CLI, Cursor, Windsurf (Devin) | `~/.agents/skills` | no, from their documentation |
| Cline | `~/.cline/skills`: add `--link ~/.cline/skills` | no, from its documentation |
| Any other | its own skills folder: add `--link FOLDER` | no |

`--claude-only` skips the links. An agent must be allowed to run commands and Python on
your computer; one that runs in the cloud cannot reach KiCad or EasyEDA.

To update:

```bash
git -C boardsmith pull
python3 boardsmith/install.py
```

A skill you edited, or already had under the same name, is left alone and listed.
`--replace NAME` takes the new version and keeps yours in `~/.claude/skills-backup/`.
If you installed v0.1.0 by copying, the changed skills are listed this way once.
`--check` shows what would happen without changing anything.

To see whether this computer has what each skill needs:

```bash
boardsmith doctor          # add --test to run the self-checks too, about two minutes
```

It only looks. For anything missing it says which skills are affected and how to fix it.

## Example prompts

Write in any language; the agent picks the skill. Replace the parts, files and numbers
with your own.

| To | Ask |
|---|---|
| Start a board | `Design a PCB from scratch: a USB-C powered temperature logger with an ESP32-C3 and a microSD card. 5 boards, hand soldered, as cheap as possible.` |
| Use EasyEDA | `Design a PCB from scratch in EasyEDA Pro: a 12 V to 5 V 3 A converter with screw terminals.` |
| Continue later | `Continue the PCB project in ~/boards/logger. Where are we, and what do you need from me?` |
| See the progress | `Open the PCB dashboard for ~/boards.` |
| Review a layout | `Review ~/boards/logger/logger.kicad_pcb before I order it. What must be fixed first?` |
| Check the parts | `Check the parts in bom.csv: ratings, stock, and cheaper alternatives.` |
| Ask a datasheet | `What is the absolute maximum input voltage of the TLV74330? Give me the file and page.` |
| Add datasheets | `Add every PDF in ~/Downloads/datasheets to my datasheet library.` |
| Calculate a trace | `How wide is a 50 ohm trace on the top layer of a 4-layer board, 0.21 mm above ground, Er 4.4?` |
| Check the heat | `My LDO drops 5 V to 3.3 V at 400 mA in SOT-223. Does it get too hot at 40 C?` |
| Check the power | `Run KiPI on logger.kicad_pcb: is the voltage drop on 3V3 acceptable at 500 mA?` |
| Answer the fab | `Here is the DFM report from the fab. Which items are real problems?` |
| First power-up | `The boards arrived. Write the first power-up plan, step by step.` |
| Change a board | `Revision A is released. Change R5 from 10k to 4.7k and tell me what else is affected.` |

The same in Indonesian: `Buat PCB dari nol: pencatat suhu bertenaga USB-C dengan ESP32-C3 dan
microSD. 5 papan, disolder tangan, semurah mungkin.`

If the agent does not pick the skill, name it: `Use the pcb-judge skill to review ...`

## Command

The installer links one command, `boardsmith`, into `~/.local/bin`. If your shell does
not find it, add that folder to your `PATH`.

| Command | What it does |
|---|---|
| `boardsmith doctor` | Is this computer ready for each skill? |
| `boardsmith dashboard [FOLDER]` | Projects and datasheets in a local web page |
| `boardsmith init [FOLDER]` | Starts a project: makes `design.toml` |
| `boardsmith status [FOLDER]` | Where a project stands and what it waits for |
| `boardsmith power [FOLDER]` | Checks the power budget |
| `boardsmith audit [FOLDER]` | Looks for files left by an autorouter |
| `boardsmith datasheet ask "..."` | Searches the datasheet library |

Designing and reviewing a board is done by asking your agent, not with this command.

## Dashboard

```bash
boardsmith dashboard FOLDER --lang en
```

FOLDER is one project, or a folder that holds several. The page opens in your
browser and follows the files as they change:

- progress through the eight stages, and what is waiting for you
- the check results, with layout findings shown on the board
- KiPI voltage and temperature maps
- decisions, files, and a warning when a report is older than the board
- datasheet search that opens the right page with the words marked

It is in English or Indonesian (`--lang id`) and works on a phone-sized screen.
It is view only, runs on this computer only (127.0.0.1) and loads nothing from
the internet.

## Datasheets

`datasheet-db` keeps your PDFs in one searchable library, in `~/Datasheets`. It is
there so that an agent reads one page instead of a whole PDF, and does not answer
from memory. Just ask your agent. From a terminal:

```bash
boardsmith datasheet import-dir FOLDER_WITH_PDFS
boardsmith datasheet ask "AD8314 absolute maximum input power"    # best pages, and recorded facts
boardsmith datasheet page 12 4                                    # read page 4 of document 12
boardsmith datasheet check 12 4 --value 17 --unit dBm --quote "Equivalent Power 17 dBm"
```

`check` answers `OK`, `NO`, or `LOOK` when the text cannot decide and the page has to
be looked at. A value is recorded as a fact only if it passes, or if it was read from
the picture and marked so. Later questions are answered from that fact.

`OK` means the value is on that page. It does not prove that it is the right column
(min, typ, max) or part variant. Search uses no language model or cloud service.

### Other agents

An agent that has the skill needs nothing more. For one that cannot read skills, the
same library is also an MCP server. For Codex:

```bash
codex mcp add datasheets -- python3 ~/.claude/skills/datasheet-db/scripts/mcp_server.py
```

For others, with the full path:

```json
{"mcpServers": {"datasheets": {"command": "python3", "args": ["/full/path/to/mcp_server.py"]}}}
```

## Requirements

- Python 3.11 or newer
- For datasheets: poppler (`pdftotext`, `pdftoppm`), for example
  `brew install poppler`
- For KiCad work: KiCad, plus
  [KiCAD-MCP-Server](https://github.com/mixelpixx/KiCAD-MCP-Server) for
  `pcb-from-scratch`, added to your agent as an MCP server named `kicad`
- For EasyEDA work: EasyEDA Pro with its command line
- For `kipi`: KiPI, installed separately

Developed on macOS. Paths to KiCad and EasyEDA in the skills are the macOS ones.
`pcb-from-scratch` can also call the `lcsc` and `jlcpcb` skills from the
kicad-happy, which is not included here.

## Status

The KiCad flow of `pcb-from-scratch` was run from schematic to Gerbers on one
small 2-layer board with KiCad 10.0.6. Its EasyEDA path was run from idea to
order files on one 4-layer, 107-part board; that board has not been built yet.
Differential pairs have not been tried.

These skills help you find mistakes. They do not replace an engineering review,
especially for mains voltage, batteries or RF compliance.

## Tests

The tests that need no CAD program also run on GitHub, on Linux and macOS.

```bash
python3 tests/test_install.py
python3 skills/pcb-from-scratch/tests/test_doctor.py
for s in pcb-from-scratch eco-change mechanical-fit stackup-impedance thermal-design audio-design schematic-review \
  power-supply-design rf-design battery-design emc-esd sensor-adc motor-load-drive \
         board-bringup easyeda-pro-cli kipi pcb-dashboard datasheet-db; do
  python3 skills/$s/tests/selfcheck.py || echo "FAILED: $s"
done
python3 skills/pcb-dashboard/tests/sheets_check.py
python3 skills/datasheet-db/tests/check_test.py
# pcb-judge needs KiCad's own Python:
/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/Current/bin/python3 \
  skills/pcb-judge/tests/run_selfcheck.py
```

## License

[MIT](LICENSE)
