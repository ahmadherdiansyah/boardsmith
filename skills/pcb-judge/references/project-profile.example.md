# Project profile (example and schema)

A project can give the judge local rules, an inventory and baselines without
changing the skill. Put a profile at the project root:

    .pcb-judge/profile.md

The judge reads it before judging when it exists (and the project is named in
the command). Without a profile, derive facts from the board and say so.

Do not copy one project's facts into the skill. The skill is generic; the
profile is local.

## Schema

### Local rules

Numbered rules that override generic advice - ownership of placement/routing,
datasheet-first requirements, design-database intent, netlist sync, test
contracts, documentation/website sync. Quote the project document that owns
each rule.

### Board inventory

| Board | Size | Cu | Footprints | Notes |
|---|---|---|---|---|
| path/to/board.kicad_pcb | W x H mm | N | N | active/historical/stage |

Include the measurement date and the tool. Re-measure before quoting.

### Netclasses and nets

| Class | Track | Clearance | Nets |
|---|---|---|---|
| Default | ... | ... | ... |
| Power | ... | ... | ... |
| RF | ... | ... | ... |

List the RF/power net names and which of them are control/bias rather than
50 ohm or high-current paths. Record plane coverage if measured.

### Checker map and traps

| Checker | Board it loads |
|---|---|
| path/to/check_*.py | board/argument |

Record symlink traps (a checker that loads a historical revision), known
pre-existing failures, and the command to diff against a baseline.

### Baselines

- ERC/DRC counts and dates, with the classes of violation.
- Parked/off-board parts and coordinates.
- Anything that looks like a defect but is deliberate.

### Safe commands

Commands proven read-only for this project (DRC to a temp file, netlist export,
judge invocation). State the machine paths that are known to work.

### Documentation effects

What must be regenerated after a change (netlist data, docs site, renders,
assembly data).

### Placement

Optional placement configuration for PL02-PL05: net_span_ratio, hot_refs (a list,
or part to temperature in C such as {"U5": 80}) and sensitive_refs. Populate them
from the datasheets; with empty lists PL03 is skipped.

### Frequencies and rates

rf.max_freq_mhz (R02 and R04 assume 2500 without it) and signal.bit_rates in Gb/s
(G08 assumes the slowest common rate of the interface without it).

### Design-database cross-check

If the project has a design database, record what the judge's DB01-DB04 found
and the reconciliation status. Treat drift as a contract question, not a board
defect.

### Gate

The project's gate command, baseline paths and the severities that fail it.
Regenerate baselines after an intentional change.

## Minimal example

~~~markdown
# PCB judge project profile - <project>

## Local rules
1. Placement and routing are user-owned; read-only judging.
2. Datasheet before pin/rating judgement (docs/datasheet/SOURCES.md).

## Board inventory (measured <date> with pcbnew)
| Board | Size | Cu | Footprints | Notes |
|---|---|---|---|---|
| hardware/board.kicad_pcb | 60 x 80 mm | 4 | 210 | active rev B |

## Netclasses
| Class | Track | Clearance | Nets |
|---|---|---|---|
| Default | 0.20 mm | 0.15 mm | all |

## Checker map
| Checker | Board |
|---|---|
| tests/check_netlist_integrity.py | hardware/board.kicad_pcb |

## Baselines
- DRC <date>: <n> violations, <n> unconnected.

## Gate
tests/check_pcb_judge.py --fail-on-new critical,high with tests/pcb-judge-baselines/.
~~~

## Rules for the profile itself

- Facts carry a date and a tool; re-measure before quoting.
- Distinguish policy (user-owned) from measurement (size, counts).
- Never put credentials, tokens or personal paths that are not needed.
- Keep it short enough to read before every judgement.
