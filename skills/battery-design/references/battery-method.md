# Battery: rules, formulas and sources

Citations: `[KEY pN]` is page N of the PDF, counted from its first page. Keys and links are in the
Sources table. Only pages that were really read are cited. A line without a key is plain physics or
arithmetic and says so.

All voltages are for cells with a charge voltage of 4.2 V, unless a line says otherwise.

## Limits

| Rule | Source |
|---|---|
| Charge to 4.2 V at most; protection opens at 4.3 to 4.35 V | [AN947 p4] |
| End of discharge about 2.8 V; protection opens at 2.0 to 2.5 V | [AN947 p4] |
| Below about 2.8 V precharge with at most 0.1 C | [AN947 p4] [AN1149 p2] |
| Charge at 1 C or less; voltage tolerance better than 1 % | [AN1149 p7] |
| 1 % too low a charge voltage costs about 8 to 9 % of the capacity | [AN947 p6] |
| Stop at 0.07 to 0.1 C, with a safety timer beside it | [AN947 p7] [AN1149 p2] |
| No charging below 0 C; half the current from 0 to 10 C; reduced voltage (4.06 V on one TI charger) from 45 to 60 C | [SLYT365 p2-4] |
| Cold charging plates lithium on the anode | [SLYT365 p2] [SANDIA p8] |
| Charged at 0.7 C and 0 C for 20 cycles, cells lost 18 % (CC-CV) to 31 % (CC) of their capacity | [MENDOZA p3] |
| Thermal runaway starts near 175 C | [SLYT365 p1] |

## Ageing

| Rule | Source |
|---|---|
| Cycle life differs by thousands of cycles between chemistries and conditions, even inside the maker's limits | [SANDIA p1] [SANDIA p13] |
| Using the full 0 to 100 % costs NCA and NMC cells 5 to 10 % after the same throughput; LiFePO4 little | [SANDIA p12] |
| No rule for temperature or current holds for all chemistries: use the cell's own data | [SANDIA p7] [SANDIA p12] |
| Raising the discharge cutoff to 3 V after some ageing gave 17 to 38 % more life in one study | [ZHU p2] [ZHU p5] |
| Cells of one batch age very differently: 26 to 75 % of capacity left at the same throughput | [ZHU p5] |

## Circuit

| Rule | Source |
|---|---|
| Do not hang the load on the cell while it charges: the charger may never see the end current | [AN1149 p5] |
| Power path: P-channel MOSFET and Schottky diode, gate pulled down with 100 kohm | [AN1149 p5-6] |
| A USB source gives 100 mA, or 500 mA after it agreed (USB 2.0) | [AN1149 p6] |
| Charger without input: a few uA from the cell at most, better below 1 uA | [AN947 p7] |
| Linear charger: worst heat just above the precharge voltage, at the highest input | [AN947 p11] |
| LiFePO4: between 34 and 93 % of charge the voltage says almost nothing | [SLYT402 p2] |

## Formulas

| Command | Formula | Source |
|---|---|---|
| charge | rate = current/capacity, compared with the limits above | [AN947 p4-7] [SLYT365 p2-4] |
| heat | (Vin - Vbat) I; junction = air + heat x theta | [AN947 p11] |
| runtime, idle | capacity x usable share/average current | arithmetic; check: 950 mAh at 500 mA lasted 105 minutes, 92 % of its label [AN1149 p7] |
| sag | V - I R | Ohm's law |
| protect | order of the levels: protection over, charger, cutoff, protection under | [AN947 p4] |

`protect` scales 4.3 to 4.35 V with the charge voltage for cells of 4.35 or 4.4 V. That is this
tool's own step; the cell's datasheet decides.

## Sources

| Key | Source | Kind | Link |
|---|---|---|---|
| AN947 | S. Dearborn, Microchip AN947, Charging Lithium-Ion/Lithium-Polymer Batteries, 2004 | manufacturer | https://ww1.microchip.com/downloads/en/AppNotes/00947a.pdf |
| AN1149 | B. Chu, Microchip AN1149, Designing a Li-Ion Battery Charger and Load Sharing System | manufacturer | https://ww1.microchip.com/downloads/en/AppNotes/01149c.pdf |
| SLYT365 | J. Qian, TI SLYT365, Li-ion battery-charger solutions for JEITA compliance, Analog Applications Journal 1Q 2010 | manufacturer journal, not peer reviewed | https://www.ti.com/lit/pdf/slyt365 |
| SLYT402 | K. Keller, TI SLYT402, Fine-tuning the Impedance Track fuel gauge with LiFePO4 cells | manufacturer journal, not peer reviewed | https://www.ti.com/lit/pdf/slyt402 |
| MENDOZA | Mendoza-Hernandez et al., Electrochemistry 88(3), 230-235, 2020 | journal | https://doi.org/10.5796/electrochemistry.20-00027 |
| ZHU | Zhu et al., Cell Reports Physical Science 4, 101464, 2023 | journal | https://doi.org/10.1016/j.xcrp.2023.101464 |
| SANDIA | Sandia study of commercial 18650 cells (LFP, NCA, NMC), OSTI 1650174 | accepted manuscript of a journal paper | https://www.osti.gov/biblio/1650174 |

## Looked for and not readable

- A 2017 RSC paper on battery ageing (access refused).
- IEC 62133 and UN 38.3: not read. Nothing here replaces them.
