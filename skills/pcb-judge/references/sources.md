# Source library and what was taken from it

Local PDFs analysed on 2026-12-13 with pdftotext -layout; every page citation in
the rule files was checked against the page itself on 2026-12-24. Page numbers in the
rule files are PDF pages, not printed page labels (they match for the two books
and for the proceedings TOC).

## 1. High-Speed PCB Design Guide.pdf

Sierra Circuits, 2020, 115 pages (vendor design guide, manufacturing
perspective). File: ~/Downloads/High-Speed PCB Design Guide.pdf.

| Pages | Used for |
|---|---|
| 10-12 | high-speed decision rule, Fm, lambda/12, propagation speed |
| 16-21 | impedance discontinuities, reflections, crosstalk, via stub, skew, attenuation |
| 28-31 | microstrip/stripline structures, controlled impedance, tolerance, net annotation |
| 32-38 | pair routing, plane margin (3W), split bridging, return vias, stitching capacitors |
| 40-41 | split planes, reference plane, matching tolerance, prepreg and pair-spacing rules |
| 44-48 | impedance calculator tolerance, stackup construction, aspect ratio, backdrill, FR4 limits |
| 50-51 | material classes by frequency (p53 is a cost chart) |
| 54-57 | glass weave, E-glass vs Si-glass Dk/Df, prepregs to avoid |
| 63-75 | PDN noise, target impedance (p65-66), capacitor resonance, decoupling loop (p72-74), plane capacitance |
| 83-88 | connector/surge placement, routing order, via hot spots, bends, serpentines, stubs |
| 89-94 | pair symmetry, compensation, same-layer matching, pad entry |
| 96-99 | return path at a layer change, reference net change |
| 101 | virtual split plane |
| 106-107 | backdrilling, via in pad, vias for thermal pads |
| 108-110 | drill/pad by class, via current capacity, microvias |

Caveat: vendor guide. Fab-specific numbers (tolerance, aspect ratio, prepreg
limits) describe Sierra Circuits' process; confirm the user's fab before
repeating them as requirements.

## 2. pcb_tutorial.pdf

David L. Jones, "PCB Design Tutorial", Revision A, 29 June 2004, 25 pages.
Freely distributable educational text. File: ~/Downloads/pcb_tutorial.pdf.

| Pages | Used for |
|---|---|
| 4-6 | schematic first, grids, working from the top |
| 7 | copper weight, track-width/current, pad shapes |
| 8 | via vs pad, conditions of the clearance table, mains spacing |
| 9 | clearance vs voltage table (IPC-2221 style), placement is most of the layout |
| 10-13 | placement strategy, 45 degree routing, power/ground proximity, dead copper, hole-count cost |
| 13-18 | single/double-sided, solder mask, rats nest, DRC, layer stackup and via types |
| 19-20 | grounding practices, star ground, microstrip vs stripline |

Caveat: 2004 text with imperial units and pre-HDI expectations. Its
fundamentals still hold; its specific numbers (for example 25 thou tracks) are
illustrative, not current.

## 3. DesignCon 2025 Compiled Paper Proceedings.pdf

1704 pages, compiled by track. File: ~/Downloads/DesignCon 2025 Compiled Paper
Proceedings.pdf. Only papers relevant to PCB layout/signal integrity were read;
titles and page ranges below are from the proceedings table of contents.

| Paper (track) | Pages | Used for |
|---|---|---|
| Fitting Lower Loss into More & Smaller Spaces (04, Chemours) | 285-302 | smooth copper and resin adhesion, loss mechanisms |
| Modeling & Parameter Extraction of 224G PCB Under Variable Temperature (04, Keysight/Founder) | 323-345 | Dk/Df at 67 GHz, loss vs temperature table, thermal margin |
| TDR Impedance & Loss with Modified Cannonball-Huray Roughness (04, FiberHome) | 346-368 | out-of-plane Dk for impedance, roughness model validity to 70-100 GHz |
| Influence of Copper Crystal Structure on Signal Integrity (04, ByteDance) | 369-389 | annealing/crystal structure, small insertion-loss effect |
| Intra-Pair Skew Electrical Delay Compensation for PCIe 6.0 (07, Intel) | 715-736 | physical vs electrical matching, ~2 ps EIPS gain at 37 mil skew |
| Pin Field Crosstalk Degradation due to PCB Manufacturing Variation (07, Intel) | 760-773 | antipad/misregistration crosstalk; smallest antipad, short breakout |
| Differential to Common Mode Conversion (07, Xsight) | 798-822 | symmetry, serpentine placement, 3D solver guidance |
| In-Situ System Level PDN Impedance Measurements (10, CU Boulder) | 1052-1078 | die-outward PDN measurement, package resonance, mounted capacitor inductance (p1069) |
| Balancing Current Density to High-Power ASICs (10) | 979-1001 | parallel vias share unevenly, ~1.7x peak to average |
| Parameter Extraction for Multi-Phase Buck Converters (10) | 1101-1121 | VRM model extraction (peripheral to layout) |
| Thermal Analysis of PGND Vias in DDR5 PMIC (10, Samsung) | 1122-1142 | PGND via count 4/14/30 vs temperature; DCR effect |
| Beyond 200G: Brick Walls of 400G Links (13, Samtec) | 1331-1355 | radiation/reflection resonances above ~80 GHz |
| Free Signal Integrity? Anisotropic Materials & Tolerances (13, Wild River) | 1388-1412 | as-designed vs fabricated loss, calibration, measured via stub (p1408-1409) |
| Innovative 224G BGA Pinmap & Via Structure (13, ZTE) | 1413-1433 | pin-map pattern: ICN 0.89 mV, 80 GHz; says nothing about stubs |
| Insertion Loss of Mechanically Roughened Conductors (13, MathWorks) | 1434-1453 | roughness alone did not add loss; disputed by p292-293 |
| Reduced Order Model of PCB Fiberglass Spatial Variation (13, Samtec) | 1522-1545 | weave skew mainly in straight sections |

Caveat: conference papers report specific test vehicles and conditions. A number
from a paper is evidence about that vehicle, not a guarantee for the user's
board. Quote the paper and its page when using one.

## What was NOT taken

- Papers on photonics, packaging, HBM/interposer, SerDes equalisation, test
  fixtures and optical modules: outside PCB-layout judgement.
- Marketing claims and cost comparisons (for example "30 percent cheaper") were
  not turned into rules.
- Thresholds in `scripts/rules.default.json` exist only where the judge can
  measure the geometry; the papers inform the text and the escalation to
  simulation.
- Source statements that are wrong, dated or contradicted elsewhere. Do not import
  them:

  | Source | Statement | Why not |
  |---|---|---|
  | HS p31 | interface impedance table | disagrees with the drawings on HS p32 |
  | TUT p7 | track width for current | less conservative than IPC-2152 |
  | TUT p14 | no minimum legend width | fabs do have one |
  | TUT p19 | split planes for star grounding | contradicts HS p85-86 |
  | TUT p20 | smaller vias have lower inductance | the reverse is true (HS p110) |
  | KICAD p8 | four layers with signals inside, power outside | loses the reference plane next to parts |
  | BAC p10 | 2 mil holds high voltage | not a clearance rule |
  | BAC p32 | no ground pins on connectors | contradicts TI p7-8 |

## Extraction method

~~~bash
pdftotext -layout "High-Speed PCB Design Guide.pdf" /tmp/hs_guide.txt
pdftotext -layout "pcb_tutorial.pdf" /tmp/pcb_tutorial.txt
pdftotext -layout "DesignCon 2025 Compiled Paper Proceedings.pdf" /tmp/designcon.txt
~~~

The proceedings TOC (pages 2-5) gives paper titles and start pages. Each
selected paper was read from its title page, abstract and conclusion/summary;
no figure content was interpreted. If a future revision of these PDFs is used,
re-check the page numbers before citing them.

## 4. Second batch (added 2026-12-13 02:39-02:40)

Seven more PDFs. The ones that added distinct rules are cited as TI, HH, BAC, UoT,
KICAD and ALT; the rest only repeats them.

| File | Pages | Verdict |
|---|---|---|
| slyp173.pdf - TI, "High Speed Analog Design and Application Seminar, Section 5: High Speed PCB Layout Techniques" | 41 | **used** (TI) - analog parasitics, bypass, return paths, stray C, thermal |
| the-hitchhikers-guide-to-pcb-design.pdf | 116 | **used** (HH) - DFM, DFT, stackup, fab/assembly data |
| Introduction-to-PCB-Design_v1.1_reduced.pdf - Bay Area Circuits, 2016 | 34 | **used** (BAC) - panelisation, fiducials, thermal relief, finishes, high-speed numbers |
| pcb_tutorial_rev1.pdf - University of Toronto, 2006 | 34 | **used** (UoT) - milled-prototype limitations only |
| Guide_to_PCB_design.pdf - B. Groenen, KiCad, 2025 | 16 | **used** (KICAD) - feedback routing p8, relief vs solid p7, revision text p11 |
| printedcircuit.pdf - Cliff Curry, 2017 | 51 | reviewed; beginner/ordering material, duplicates TUT and BAC |
| file_736.pdf - "Guidelines for PCB Design" (Altium blog compilation) | 22 | **used** (ALT) - coplanar line p18, solder mask and impedance p21; the rest is blog-level |

Page map for the used sources:

| Source | Pages read | Used for |
|---|---|---|
| TI | 2-4, 6-8, 11-13, 15-16, 23-25, 30-31, 35-41 | trace/plane/via parasitics, return current, bypass rules (<0.5 cm, L:W 3:1, no via in pin path), 4 ground vias, stray C, series isolation, example layout |
| HH | 12-15, 44-53, 54-57, 63-65, 79-91, 94-102, 104-106, 113 | DFM vs fab capability, copper weight vs clearance, test points, stackup cost, Gerber/IPC-2581/IPC-D-356, BOM/CPL/stencil |
| BAC | 10, 23-32 | planes, bypass values, microstrip/stripline, panelisation, fiducials, thermal relief, finishes, submission checklist, high-speed numbers (10 mil to plane, >25 MHz multiple planes, 150 mil plane recess) |
| UoT | 5-10 | milling flow, non-plated vias, 16 mil min routing, package pitch limit |

Caveats: TI SLYP173 is a seminar deck (formulas are approximations); HH is a
practitioner book with a fictional narrative around the rules; BAC is a fab
application note (its process numbers are Bay Area Circuits'); UoT describes
in-house LPKF milling, not commercial fabrication.


## 5. Physics references (standards and papers)

The formulas, their limits and their sources are in `physics-sources.md`. What each
rule cites, with page or clause, link or DOI, and how the source was read (full
text, summary, abstract or second-hand), is in `scripts/evidence.json`, which the
judge prints under every report.

Read in full or in the cited part: ECSS-Q-ST-70-12C, the TI, ST and National notes,
Jouppi, Polar AP8204, LearnEMC, the IPC technical papers of Smetana and Shea,
Lentz and Smith, Meiguni 2021, Ponchak 2001, Wu 1995, Fang 2023, and the JLCPCB and
PCBWay capability pages. Known only through an abstract, a summary or a
reproduction: Kushta 2003, Simonovich 2011, Hubing 1995, Fan 2001, Kim 2005,
Kayano 2004, Cui 2000, Riener 2022, Steinberger 2022, Rosas 2008, Hammerstad and
Jensen 1980, Wheeler 1978, Ghione and Naldi 1987, Goldfarb and Pucel 1991,
IPC-2221B. No IPC standard was opened itself: IPC-2152 and IPC-2221 are quoted
through ECSS, Jouppi and Altair.


## 6. Crystal and ESD sources

| Key | Source | Type | Used for |
|---|---|---|---|
| AN2867 | ST, AN2867 Rev 25, Oscillator design guide for STM8/STM32 | app note | crystal placement, load caps, guard ring, gm margin |
| DS70005591 | Microchip DS70005591D, section 2.7 | data sheet | 12 mm between crystal circuit and pins |
| SLVA680 | TI SLVA680A, ESD Protection Layout Guide | app note | TVS near the connector, no via before it |
| MEIGUNI21 | Meiguni et al., IEEE Trans. EMC 63(5), 2021, doi:10.1109/TEMC.2021.3071644 | journal | residual current against trace lengths |
| IEC61000-4-2 | IEC 61000-4-2, Electromagnetic compatibility - ESD immunity test | standard | test levels and method only, not layout |
| MONTROSE6 | Montrose, Printed Circuit Board Design Techniques for EMC Compliance, ch. 6, doi:10.1109/9780470545676.ch6 | book chapter | TVS at connector, short return |

AN2867 was read from the vendor PDF (section 7, pp. 45-50); IEC 61000-4-2 is
cited by standard number (not reproduced); Montrose is a book chapter cited by
DOI. None of these prove ESD immunity - that needs the IEC test on the bench.
