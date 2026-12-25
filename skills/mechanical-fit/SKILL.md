---
name: mechanical-fit
description: >-
  Check that a PCB fits its enclosure and that its mechanical stack closes:
  board outline and mounting holes, connector overhang, component height map,
  display/lens stack, keepouts, and a worst-case/RSS tolerance stack. Universal:
  works from a stack YAML or CLI dimensions; board outline, holes and
  connector positions come from the KiCad board or its drawing. Use when asked about enclosure fit, "muat
  tidak", mounting holes, connector access, display stack, tolerance stack, or
  before releasing a mechanical revision. Read-only for the PCB.
argument-hint: "[stack.yaml | --dim ...]"
---

# Mechanical fit

Electrical correctness does not save a board that cannot be screwed into its
case or whose connector cannot reach the opening. This skill makes the
mechanical stack explicit and calculates the tolerance.

## Guardrails

- Read-only. Never move a connector, hole or footprint; report the needed
  change as a handoff.
- Measurements come from CAD, the fab drawing or calipers. Do not estimate a
  height from a photo.
- State the tolerance source (drawing, ISO 2768 class, supplier datasheet) and
  whether the check is worst case or statistical.
- A CAD assembly is not a fit check; check the tolerance stack and the real
  parts.

## Workflow

### 1. Collect the envelope

Enclosure inner dimensions, wall thickness, lid/recess depth, mounting boss
positions and heights, connector openings, display window, and the panel or
gasket thickness.

### 2. Collect the board facts

Board outline and thickness, mounting hole positions/diameters, connector
positions and overhang, tallest parts and their locations, display/mechanical
stack, and any keepout that depends on the case.

### 3. Build the stack

List each dimension with nominal and tolerance, and a direction (+1/-1). Use
examples/display-stack.example.yaml. Include PCB thickness, standoffs,
connector body, display, glass, gasket and case recess.

### 4. Calculate

~~~bash
S=~/.claude/skills/mechanical-fit/scripts
python3 $S/stack_calc.py --file stack.yaml --limit 12.0
python3 $S/stack_calc.py --dim "pcb=1.6:0.16:0.16:1" --dim "standoff=5:0.1:0.1:1"
python3 $S/stack_calc.py --file gap.yaml --min-limit 0.3      # a gap that must stay open
python3 ~/.claude/skills/mechanical-fit/tests/selfcheck.py       # verify the calculator itself
~~~

--limit checks the stack's maximum (interference); --min-limit checks its
minimum (a clearance that must not close). Exit 1 when either fails. A
dimension with direction -1 is subtracted, so its plus tolerance lowers the
total.

Worst case adds every tolerance in one direction; RSS combines them as
sqrt(sum(tol^2)). Use worst case for interference, RSS for a statistical view;
both assume independent, centred tolerances.

### 5. Check interfaces

- Mounting holes: position, diameter vs screw boss, head clearance, keepout.
- Connectors: opening alignment, overhang, mating depth, cable bend radius.
- **Cables plugged in**: repeat the height and side clearance with the plug's
  overmould, battery and neighbouring boards fitted. The overmould is thicker
  than the receptacle (examples/cable-plug.example.yaml).
- Height: tallest part under the lid, under the display, near a metal part.
- Display: window alignment, gasket compression, FPC bend.
- Thermal: expansion at the worst temperature; different CTE materials.
- Safety: creepage/clearance to the enclosure if mains or high voltage.

### 6. Hand off

Record the stack file, the limit, the result, and the parts measured. A
mechanical change that is not in the stack is not checked.

## Reference map

| Topic | File |
|---|---|
| Standards, checklist, tolerance method | references/mechanical-method.md |
| Example stacks | examples/display-stack.example.yaml, examples/cable-plug.example.yaml |
| Calculator | scripts/stack_calc.py |

## What this does not prove

- That the real moulded parts are within the drawing tolerance.
- That the assembly is serviceable (screw access, cable routing).
- That it survives drop, vibration or thermal cycling; those need tests.
