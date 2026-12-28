# Rule index

Every finding the judge can emit. `scripts/evidence.json` holds the same basis
with the page or clause of each source, its link or DOI, and how it was read;
the self-check fails when this table and that file disagree.

**Severity is this skill's own ranking.** No standard assigns it.

| Basis | Meaning |
|---|---|
| file | a fact from your files: geometry, a net class, a value you declared, the editor's DRC |
| sourced | the principle and the number are both in the cited source |
| principle | the source states the principle and gives no number |
| screening | the principle is cited; the number is a trigger without a published source, so never above medium (R03 excepted: no plane at all is high) |

Thresholds can be changed in a --rules file (`thresholds`, `rf`, `signal`,
`placement`). A fab's own capability page always wins over the S rules.

## Structure and stackup

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| S01 | critical | board outline not closed | file |
| S02 | low | size differs from --expect-size | file |
| S03 | medium | layer count differs from --expect-layers | file |
| S04 | info | no stackup in the file | file |
| S05 | low | stackup thickness differs from the board thickness | file |
| S06 | info | tracks narrower than their net class, one row for all | file |
| S07 | medium | via ring < 0.125 mm | sourced: PCBWAY, ECSS |
| S08 | low / high | drill < 0.20 mm / < 0.15 mm | sourced: PCBWAY, JLCPCB |
| S09 | medium / high / info | copper < 0.25 mm / < 0.20 mm from the edge; info when only connector pads are | sourced: PCBWAY, JLCPCB, ECSS |
| S10 | low | footprint anchor outside the outline (parked parts) | file |
| S11 | high / medium / info | pours saved without copper: high when every GND pour is empty (plane checks are then skipped); medium when the saved copper is out of date (KiCad with --drc, EasyEDA always) | file |
| S12 | info / medium | board thickness over via drill > 8:1 / > 10:1 | sourced: PCBWAY, ECSS |
| S13 | info / medium | ring of plated through-hole pads < 0.20 mm / < 0.18 mm on 2 layers, < 0.15 mm on more | sourced: JLCPCB, PCBWAY |
| S15 | high | only when no DRC ran: pads of one net that no track, via or filled pour joins. With --no-drc the count goes to Not judged instead | file |
| S14 | info / high | track < 0.127 mm, or 0.178 mm on 2 oz / below the fab minimum 0.10 (0.09 multilayer), 0.16 (0.15) on 2 oz | sourced: JLCPCB, PCBWAY |

## Power

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| P01 | medium / high | more than 10 mm of track rated below the expected current / below half of it | sourced: ECSS, JOUPPI |
| P03 | low / medium / info | supply pin to its nearest capacitor > 5 mm / > 10 mm; info when a power and a ground plane are at most 0.5 mm apart | screening: HUBING95, FAN01, LEARNEMC-PDN, SLYP173 |
| P04 | info | inner-layer GND pour < 45 % of the board | screening: ECSS |
| P05 | medium / high | copper area below the thermal estimate / estimated rise over twice the allowed one (--thermal) | sourced: SNVA419 |
| P06 | medium / info | two hot tracks side by side exceed their joint rating at a gap up to 2.54 mm / up to 25 mm | sourced: ECSS, JOUPPI |
| P07 | medium | supply pin on a net without any capacitor | principle: SLYP173 |
| P08 | medium | vias of a net rated below its expected current | sourced: ECSS, JLCPCB |
| P09 | info / medium | exposed pad without a via; medium when you declared the part hot | principle: SLUA271, SLMA002 |
| P10 | medium | feedback trace within 1 mm of the switch node, or under it | screening: ECSS |
| V01 | medium / high | track spacing below the table / below half of it, for the voltages you declare | sourced: IPC-2221B |

## RF

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| R01 | medium | RF track narrower than its net class | file |
| R02 | info / medium | nearest GND via of an RF via beyond a twentieth / a quarter of a wavelength at rf.max_freq_mhz (2500 when not set) | sourced: ROSAS08, STEINBERGER22, PONCHAK01 |
| R03 | high / medium | no plane beside an RF track / a power plane, or GND under less than 95 % of it | screening: ECSS, KIM05, FANG23 |
| R04 | medium | RF net branches | principle: SPRAAR7 |
| R05 | medium | RF track beside a foreign net within 3 heights (at most 0.762 mm) for 5 mm | sourced: LEARNEMC, SPRAAR7 |
| R06 | high | copper inside a rule area that forbids it, footprint keep-outs included | file |
| R07 | info | antenna net without any keep-out | principle: SWRA161 |
| R08 | medium | Z0 more than 15 % off 50 ohm | screening: HJ80, WHEELER78, GHIONE87 |
| R09 | low | GND pad of an RF connector without a via within 2 mm | screening: RIENER22 |
| R10 | info | no shunt or series part within 10 mm of the RF connector | screening: SLVA680 |
| R11 | medium | TX and RX tracks within 3 heights (2 mm when unknown) | sourced: LEARNEMC |
| R12 | medium / low | series resistor in the RF path / shunt part without a GND via within 1.5 mm | screening: GOLDFARB91 |

## Signal

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| G01 | medium | signal via without a GND via within 5.08 mm | sourced: SPRAAR7, STEINBERGER22 |
| G02 | info | no series resistor on a clock | principle: ECSS |
| G03 | info / medium | pair skew > 1.27 mm / > 3.81 mm on USB 2.0 and slower, > 1.27 mm on fast links | sourced: SPRAAR7, SPRABT8 |
| G04 | info | pair in no net class of its own | principle: SPRAAR7 |
| G05 | low / medium | clock beside another track within 3 heights (at most 0.762 mm) for 10 mm: its own bus / another net | sourced: LEARNEMC, SPRAAR7 |
| G06 | low | pair gap varies more than 1.5x away from the pads | screening: ECSS |
| G07 | medium | Zdiff more than 20 % off target | screening: SPRAAR7, SNLA035, HJ80 |
| G08 | medium | via stub longer than 7.62 mm divided by the bit rate in Gb/s | sourced: AP8204, KUSHTA03, SIMONOVICH11 |
| G09 | medium / info | fast net without a plane beside it / over a power plane | screening: ECSS, KIM05, FANG23 |
| G10 | medium | declared length group exceeds its tolerance | file |
| G11 | medium | reference plane changes net and no capacitor joins the two within 5 mm | screening: SPRAAR7, CUI00 |
| G12 | low | GND plane ends within 2.29 mm beside a fast track | sourced: SPRAAR7, KAYANO04 |
| G13 | low | legs of a pair differ in layers or vias | principle: CONNOR13, SPRAAR7 |
| G14 | low | track folds back within 3 heights (at most 0.762 mm) of itself for 5 mm | sourced: WU95, LEARNEMC |

## Audio

Which nets are audio comes from `audio.speaker_patterns` and `audio.input_patterns`.

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| A01 | medium / low | speaker output for 10 mm beside (3 heights, at most 0.762 mm), or right above or below on the next layer: an audio input / another signal | screening: SLAA896, LEARNEMC |
| A02 | info | speaker tracks narrower than 0.762 mm, with their resistance | sourced: SLAA896 |
| A03 | medium | audio input for 10 mm beside, or above or below, a converter's switch node or an RF track | screening: SLYT199, LEARNEMC |
| A04 | low | on a board with RF nets, audio input track as long as a quarter wave at rf.max_freq_mhz (2500 when not set) | sourced: SNAA050, SBOA128 |

## Crystal and ESD

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| C01 | medium | crystal more than 12 mm from its MCU pin | sourced: DS70005591, AN2867 |
| C02 | info | load capacitor more than 5 mm away, or none found | screening: AN2867 |
| C03 | medium | foreign copper under the crystal | principle: AN2867, DS70005591 |
| E01 | medium | TVS nearer to the chip than to the connector | principle: SLVA680, MEIGUNI21 |
| E02 | info | connectors without any ESD part | principle: SLVA680 |
| E03 | low | TVS on the other side of the board from its connector | principle: SLVA680 |

## Placement

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| PL02 | info | fast net spans more than 60 % of the board diagonal | screening: ECSS |
| PL03 | medium / info | hot part too near a sensitive one: 7.62, 15.24 or 38.1 mm for 40, 60 or 100 C; info while the temperature is assumed | sourced: SNOAA01 |
| PL04 | high | footprint inside a rule area that forbids footprints | file |
| PL05 | low / info | test point under another part / closer than 2.54 mm to one | principle: ECSS, ICT |

## Manufacturing

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| M01 | info | silkscreen over exposed pads | screening: JLCPCB |
| M02 | low / info | courtyards overlap (KiCad polygons) / boxes around body outlines overlap (EasyEDA) | file |
| M03 | info | no test points | principle: ICT |
| M04 | info | fewer than three fiducials | sourced: BAC, JLCPCB |
| M05 | low / info | one pad solid in a pour: 0402 and smaller / 0603 | screening: LENTZ21, ECSS |
| M06 | low | through-hole pin solid in a pour, unless its net carries 1 A or more | principle: ECSS |
| M07 | low / info | test point < 0.89 mm (bottom) or 1.02 mm (top) / < 1.27 mm | sourced: ICT |
| M08 | medium | copper within the screw head plus 0.5 mm | sourced: ECSS, ISO7045 |
| M09 | medium | open via in a solder pad | principle: SHEA, SMETANA, JLCPCB |
| M11 | info | no revision or date text on the board | principle: KICAD-GUIDE |

## Design database

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| DB01 | medium | part in the database, not on the board | file |
| DB02 | medium | part on the board, not in the database | file |
| DB03 | medium | one database net split across board nets | file |
| DB04 | info | same pads, different net name | file |

## DRC

| ID | Severity | Fires when | Basis |
|---|---|---|---|
| D00 | info | no DRC tool found | file |
| D01 | info | the DRC gave no report | file |
| D02 | info | the DRC did not run | file |
| D-* | per type | violations and unconnected items from the editor's own DRC, worst one quoted; with --parity (KiCad) also board against schematic | file |

## Waivers and gates

- --waive file.json marks matching findings as waived; they stay in the JSON
  with a reason but are excluded from counts, the report severity sections and
  --fail-on.
- Waivers match by id (exact finding fingerprint) or by rule plus optional
  net, layer, refs; expires (YYYY-MM-DD) stops suppressing after that date.
- --fail-on critical,high returns exit code 2 when an active finding remains.
  Exit 2 means "gate failed"; 0 means clean or fully waived; 1 is reserved for
  usage/analysis errors.

## Schema

The JSON report carries schema: 1 and tool.version. Each finding has `basis`
({kind, text, sources}) and the report has `sources` for the rules that fired.
Consumers should check schema before parsing; an added field or rule does not
bump the schema, a rename or removal does.
