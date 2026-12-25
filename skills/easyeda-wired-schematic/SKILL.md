---
name: easyeda-wired-schematic
description: Generate a readable EasyEDA Pro schematic with real wires between parts (not a net label on every pin) from a parts-and-nets list - routes orthogonal wires with an A* router, places GND/power symbols, names each net once, links pages with named stubs, previews it as PNG, pushes it into the open EasyEDA project and proves the result by comparing the netlist pin-for-pin. Use this whenever the user wants an EasyEDA schematic drawn, rebuilt, redrawn "with real connections", made easier to follow, or generated from a netlist/BOM/design spec, or when parts of a wired EasyEDA schematic need re-routing after a part change.
---

# Wired schematics for EasyEDA Pro

People follow a schematic by tracing wires. A sheet where every pin just carries a net label is correct but hard to
read, so this skill draws real wires inside each page and keeps labels for what really needs them: power symbols, and
one name where a signal leaves the page.

It needs the **easyeda-pro-cli** skill (its `inv.sh`, `lcsc.js`, `netlist.js`, `cmpnet.py`, ...). Read that skill's
SKILL.md first if you have not used EasyEDA from the CLI in this session; its safety rules apply here too
(back up, the PCB belongs to the user, never close their GUI session).

## Pipeline

```
design.json + geo.json --wired_router.py--> wired_plan.json, intended_nets.json, wired_<page>.png
                                    look at the PNGs, move parts, re-run until it reads well
wired_plan.json --push.py--> EasyEDA (clear, place, check pins, symbols, NC, wires, names, save)
                         --> netlist == intended_nets (cmpnet), DRC, png/<page>.png
```

```bash
WS=~/.claude/skills/easyeda-wired-schematic/scripts
CLI=~/.claude/skills/easyeda-pro-cli/scripts
python3 $WS/wired_router.py design.json geo.json OUT      # exit 1 = something did not route
python3 $WS/push.py OUT [--pages 02_Power,03_MCU]         # exit 0 = every step clean and netlist matches
```

A small worked example (9 parts, 1 page: USB-C input, 3.3 V LDO, power LED, output connector) is in
`examples/usb-c-ldo/`: `design.json` and `geo.json`. Read it before writing a new design file. It has no custom symbol
and no net that crosses pages; `references/design-format.md` covers `geo`, `existing` and `stubs`.

## 1. Write design.json

Format: `references/design-format.md`. In short: `power` (which nets are Ground/Power symbols), `parts` (LCSC id and
the net on **every** pin; `null` = no-connect), and per page `place` (x, y, orientation of each part), optional
`clusters` and `stubs`.

- Get the nets from the source of truth the user has (their netlist, a design database, datasheets). Check pin numbers
  against the datasheet and the symbol: `lcsc.js` returns each pin's number *and name*.
- `geo.json` is the symbol geometry per LCSC id: run `$CLI/inv.sh $CLI/js/lcsc.js '{"ids":[...]}'` and save its
  `value`. A symbol with no LCSC id (custom/embedded) goes under `design.json` → `geo` with an `existing: true` part
  that is already on the page; push moves it instead of re-adding it.
- Every intended net is written to `intended_nets.json` by the router; that file is what the final check compares against.

## 2. Lay the page out (this is where the readability comes from)

The router only finds wires; where the parts sit decides whether the page reads well. Think like a schematic drafter:

- Signal flow left to right (connector or source on the left, load on the right); a chain of passives on one row
  (`h` orientation), shunt parts hanging below it (`v-`, pin 1 up toward the signal).
- Decoupling caps beside the pin they serve; put them in a `cluster` with that power pin so they share one symbol and
  are wired to the pin rather than each getting their own symbol.
- Leave 40-60 units between neighbours for wires and text; keep clear of the title block (default x > 455, y < 205)
  and inside the frame (40..1130 x 40..790 on A4).
- Positions on a 10-unit grid keep every pin on the router's 5-unit grid (it stops with "off grid" otherwise).
- Orientation: `'h'` pin 1 left, `'h-'` pin 1 right, `'v'` pin 1 bottom, `'v-'` pin 1 top, or `[x, y, rot, mirror]`
  for ICs (rotation CCW, applied before the x-mirror).

Run the router and **look at every `wired_<page>.png`** (Read the image). Long detours, wires through crowded areas
or crossings usually mean a part is in the wrong place, not that the router needs tuning. Move it and run again; each
run takes seconds. When a net fails, the router retries with the failing nets first (12 attempts) and reports what is
left; fix placement for those.

## 3. Push and prove it

`push.py` backs up the project's `sch/` folder into OUT first, then per page: clear it (all parts except `existing`
ones, all symbols, all wires), add parts and compare every pin with the plan, add symbols and no-connects, add every
wire with its net, hide the repeated names and save the page. Then it sets passive names to their values and checks:

- `cmpnet.py` against `intended_nets.json` must say `matched N of N` with nothing unexpected. This is the proof.
  With `--pages`, only the parts on those pages are judged.
- DRC: report the counts. `ATTRMATCHCODE` on inductors is cosmetic. `SHOWFLOATING` means a wire end touches nothing.
- PNGs in `OUT/png/`: open them and check they look like the previews.

Afterwards, tell the user what changed and that re-added parts got new IDs, so the PCB needs *Import Changes*.
Do not run it yourself unless they ask.

## When something goes wrong

- **Wires drawn but nets split into `$1Nxx`:** a wire was added without `net`, or a point lies in the middle of a
  segment instead of at an end. The router's own check catches the second case; `wires.js` always passes `net`.
- **"pins ... want ..." from place.js:** the symbol in the library differs from `geo.json` (re-fetch with `lcsc.js`),
  or rotation/mirror is wrong.
- **A designator "became" another one:** it is still used on a page you did not clear.
- **Page rename/create returns false:** the project tree updates asynchronously; `pages.js` retries and waits.
- **Changing a part later** (e.g. a package swap): update `lcsc` (and the pin map if the vendor numbers pins
  differently - LEDs do), fetch its geometry, re-run the router and push only the affected pages with `--pages`.

## Files

- `scripts/wired_router.py`: planner (A* router, symbols, names, self-check, PNG previews)
- `scripts/push.py`: writes a plan into the open project and verifies it
- `scripts/js/`: `pages.js`, `clear_page.js`, `place.js`, `flags_nc.js`, `wires.js` (editor scripts used by push.py)
- `references/design-format.md`: design.json fields
- `examples/usb-c-ldo/`: a complete design.json + geo.json
