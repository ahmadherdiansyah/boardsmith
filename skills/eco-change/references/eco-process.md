# ECO process

## Why a record

A PCB change touches several artifacts that are not the same file: schematic,
netlist, board, BOM, design database, firmware pin map, documentation and the
website data derived from the netlist. A change that updates one and not the
others leaves the project inconsistent, and the inconsistency is usually found
at fabrication or bring-up, when it is expensive.

The ECO record makes the intended scope explicit and gives the reviewer
something to sign that is more than a diff.

## Change classes

- **Electrical:** a part, value, net or connection changes. Gates: ERC, netlist
  vs PCB, DRC, BOM diff, firmware pin map and build.
- **Mechanical:** outline, hole, height, connector or enclosure. Gates: DRC,
  mechanical fit, current renders/assets.
- **Firmware:** pin map, driver, variant header. Gates: firmware build, host
  tests, pin contract tests.
- **Documentation:** text, diagrams, generated data. Gates: docs build, link
  and asset freshness checks.
- **Mixed:** treat as the union, but keep one record per logical change.

## Impact analysis

For each affected ref or net, ask:

1. Schematic: symbol, pin, net label, no-connect.
2. PCB: footprint, pad, net name, placement, routing, zone, DRC.
3. BOM: MPN, value, quantity, DNP, alternates, lifecycle.
4. Design database: component record, net membership, variant.
5. Firmware: pin map, driver, variant header, build flags.
6. Documentation: pinout, BOM table, block diagram, generated site data.
7. Tests: any curated per-refdes contract that names the changed part.

If the answer is "nothing else", write that down; it is a claim the reviewer can
check.

## Verification gates

- Record the exact command and the result, not just "tested".
- A failed gate blocks the change; a waived gate needs a reason and a name.
- Re-run the gates after resolving a conflict; a stale pass is not evidence.
- For released boards, compare against the previous revision, not against a
  memory of it.

## Approval

- One named reviewer, a date, and the scope they reviewed.
- The reviewer signs the record (or the commit that contains it), not a chat
  message.
- If the change is safety, RF, thermal or compliance relevant, add the domain
  owner.

## Versioning and rollback

- Name the ECO in the commit message and the revision notes.
- Keep the old BOM/part data until the new revision is proven.
- Rollback must be possible without re-deriving the design: revert commit,
  restore BOM, re-run the same gates.
- If a part is obsolete, record the replacement and the stock situation.

## Communication

- Tell the fab/assembly house which revision and which BOM/CPL they must use.
- Tell firmware which pin map changed and which build is paired.
- Update the bring-up plan if a rail, test point or connector moved.

## Common mistakes

- Changing the schematic and not syncing the PCB (net names drift).
- Changing the BOM but not the design database (or the reverse).
- Moving a pin and not updating the firmware variant header.
- Updating the board and not the derived documentation/site data.
- A record with "tested" and no command or result.
- Rolling several unrelated changes into one ECO, making rollback impossible.
