# Verification matrix

Pick the gates for the change class; record command and status in the ECO
record. Commands are examples, not a fixed contract: use the project's own
scripts and note the exact invocation.

## Electrical

| Gate | Example evidence | Blocks when |
|---|---|---|
| Schematic ERC | kicad-cli sch erc --exit-code-violations | new violation |
| Netlist vs PCB | project netlist/PCB consistency checker | net split/merge or pad mismatch |
| DRC | kicad-cli pcb drc --exit-code-violations | new violation at the chosen severity |
| BOM reconciliation | BOM diff by ref | missing/extra/changed ref not in affected |
| Firmware pin map | variant header / pin contract test | pin or net moved without firmware |
| Build | firmware build for the target variant | compile failure |
| Documentation | docs data regeneration + docs check | stale derived page |

## Mechanical

| Gate | Example evidence | Blocks when |
|---|---|---|
| DRC | kicad-cli pcb drc | edge/courtyard/hole violation |
| Fit | enclosure/keepout check, 3D render | part or connector does not fit |
| Assets | render/website assets refresh + check | stale image |
| Assembly | CPL/courtyard | placement or orientation broken |

## Firmware

| Gate | Example evidence | Blocks when |
|---|---|---|
| Build | pio run / cmake / make for the variant | compile or link failure |
| Host tests | project unit tests | regression |
| Pin contract | variant header vs design database | pin map drift |
| Release notes | changelog/version | version not bumped |

## Documentation

| Gate | Example evidence | Blocks when |
|---|---|---|
| Docs build | site build/check | broken link or stale data |
| Generated data | netlist/BOM regeneration | data behind schematic |
| Assets | image freshness check | stale render |

## Sign-off table

| Gate | Command | Result | Evidence | By | Date |
|---|---|---|---|---|---|
| | | | | | |

A gate that is not run is "not-run", not "pass". A gate that is waived needs a
reason in the record.
