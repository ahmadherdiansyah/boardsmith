# Mechanical method and sources

## Standards

| Source | Covers | Evidence level |
|---|---|---|
| ISO 2768-1:1989 | general tolerances for linear/angular dimensions without individual tolerance | standard |
| ISO 286-1:2010 | limits and fits (holes/shafts) | standard |
| IPC-2222B (2020) | sectional design standard for rigid organic PCBs, mechanical requirements | standard |
| IPC-2221B | generic PCB design, including mechanical/assembly considerations | standard |
| IPC-A-610 | assembly acceptability and component clearance | standard |
| IPC-7351B | land patterns (pad geometry, not enclosure fit) | standard |
| IEC 62368-1 | safety clearances/creepage for audio/video/IT equipment | standard |

Fit is not one standard: it is a tolerance stack plus the interface drawings.
State the drawing/tolerance class you used.

## Checklist

### Board and mounting

- Outline dimensions vs case inner envelope; corner radii and cut-outs.
- Mounting hole position, diameter, pad/keepout, screw head and washer space.
- Boss height vs board underside; standoff compression; board thickness.
- Panel/break-away tabs and their clearance to the case.
- Fiducials/tooling holes not blocked by the case.

### Connectors and access

- Connector position vs opening; overhang and mating depth.
- Cable bend radius and strain relief.
- Plug overmould against everything near it, with the battery and the mating board in place.
- USB/audio/SD insertion path; finger access.
- Antenna keepout vs metal case or battery.

### Height and display

- Tallest components vs lid/recess, including tolerance and thermal expansion.
- Display window alignment, gasket compression, glass thickness.
- FPC bend radius and connector ZIF access.
- Buttons/keypad travel and alignment.

### Thermal and safety

- Clearance to hot parts and to the battery.
- Creepage/clearance to the enclosure for mains/high voltage (IEC 62368-1).
- CTE mismatch between PCB, metal boss and moulded case.

## Tolerance stack

Worst case:

~~~text
max = sum(nominal * dir) + sum(plus * |dir|)
min = sum(nominal * dir) - sum(minus * |dir|)
~~~

RSS (statistical, independent centred tolerances):

~~~text
tol_rss = sqrt(sum(max(plus, minus)^2))
~~~

- Worst case is the safe check for interference.
- RSS is an estimate; it is not a guarantee and assumes a capable process.
- Include every contributor: PCB thickness, standoff, connector body, display,
  gasket, case recess, plating, adhesive.
- A dimension with no stated tolerance defaults to the drawing's general
  tolerance (ISO 2768 class); do not assume zero.

## Measurement

- Calipers for prototypes; CMM or a controlled fixture for production.
- Record the part, serial/lot, instrument and temperature.
- CAD assembly shows nominal only; the stack shows the tolerance.

## Common failures

- Connector overhang ignored until the case is moulded.
- Display window aligned to the PCB outline but not to the active area.
- Screw boss taller than the standoff, bending the board.
- Tallest part under the lid at nominal, failing at the tolerance limit.
- Battery swelling or thermal expansion not in the stack.
