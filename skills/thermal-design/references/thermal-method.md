# Thermal method and sources

## Standards and papers

| Source | Covers | Evidence level |
|---|---|---|
| JEDEC JESD51-1, JESD51-2A | theta_JA measurement, natural convection | standard |
| JEDEC JESD51-7 | high-effective-conductivity test board | standard |
| JEDEC JESD51-14 | transient dual-interface theta_JC | standard |
| IPC-2152 (2009) | current capacity vs temperature rise | standard |
| ECSS-Q-ST-70-12C D.2 | IPC-2152 curve fit used here | standard (fit) |
| TI AN-2020 (SNVA419C) | board-area rule, thermal-via resistance | app note |
| "Experimental Validation of Analytical Models for Through-PCB Thermal Vias", Therminic 2020, doi:10.1109/Therminic49743.2020.9420502 | analytical via models | paper |
| "Thermal resistance modelling and design optimization of PCB vias", Microelectronics Reliability 2018, doi:10.1016/j.microrel.2018.07.028 | via thermal optimization | paper |
| DesignCon 2025, "Thermal Analysis and Optimized Design for Power Ground Vias of PMIC in DDR5 DIMM", pp. 1122-1142 | PGND via count vs temperature | conference |

## theta_JA is board-dependent

JESD51 defines the test board and conditions; JESD51-7 uses a high-effective-
conductivity board, JESD51-2A still air. Two datasheets can quote very
different theta_JA for the same package because the board differs. Always state
the condition and, for a real design, measure in the enclosure.

## Board area rule of thumb

TI AN-2020, natural convection, copper on both sides, no enclosure restriction:

~~~text
A_board(cm2) ~= 500 / (delta_T / P - theta_JC)
~~~

With theta_JC = 0 and 1 W / 40 C, that is 12.5 cm2; TI quotes 15.29 cm2 per
watt for a two-sided board. Treat the formula as an optimistic bound. Airflow
can roughly halve the area; a heat sink changes the model entirely.

## Thermal vias

One-dimensional cylinder through the board:

~~~text
R_via = L / (lambda_Cu * pi * (r_outer^2 - r_inner^2))
~~~

lambda_Cu ~ 0.4 W/(mm*K); plating is the fab's thickness (often 20-25 um).
For a 0.3 mm drill, 25 um plating, 1.6 mm board, the estimate is about
185 C/W per via; 16 in parallel about 12 C/W. TI's examples (8 mil closed via
~128 C/W, 4x4 array ~16 C/W) use different geometry; use the geometry you have.

Vias help only if they connect to copper that spreads the heat. A via into a
dead copper island is a dead end.

## Design rules

- Thermal pad soldered to a copper area, connected to inner planes by vias.
- Copper spreading area matters more than thickness at low power; at high power
  the plane and airflow dominate.
- Keep hot parts separated from temperature-sensitive ones; check the
  datasheet derating for the sensor/reference/crystal.
- Thermal relief for hand soldering reduces the heat path; do not use it on a
  power pad that needs spreading.
- Enclosure: venting, metal contact, thermal interface material; a sealed
  plastic box is the worst case.
- Component placement: keep the heat source away from the board edge if the
  enclosure conducts heat there, and away from electrolytic capacitors.

## Measurement

- Steady state: wait until the temperature changes less than ~1 C in 5 minutes.
- Record ambient, load, airflow, enclosure, instrument and location.
- Thermal camera: check emissivity and reflections; a thermocouple is a
  cross-check.
- Junction temperature is inferred from case/board unless the part has a
  thermal diode; state the method.

## Evidence and limits

The formulas are estimates; JESD51 defines how theta was measured, not how your
board behaves. For a safety or reliability limit, simulate and measure the
real enclosure at the worst ambient.
