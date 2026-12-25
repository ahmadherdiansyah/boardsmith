# KiPI setup schema (.kipi-setup.yml)

KiPI saves this file next to the board when you press Save or Solve. The GUI is
the easiest editor, but the file is plain YAML and intended to be edited by
agents. Version 1.0.2 writes format_version: 2; missing keys fall back to the
dataclass defaults, but a complete file is safer to review.

## Top level

| Key | Type | Meaning |
|---|---|---|
| format_version | int | must be 2 |
| nets | null or list[str] | ticked power nets; null = all power nets selected in the GUI |
| excluded_nets | list[str] | nets removed from the power selection |
| vrms | list | sources, LDOs, switchers, isolated converters |
| loads | list | current consumers and their tolerance |
| links | list | series elements between nets (fuse, ferrite, FET, sense resistor) |
| caps | list | capacitor models used by AC/noise |
| probes | list | named measurement points |
| packages | list | package thermal/electrical overrides |
| settings | map | mesh, via plating, resistivity, solver |
| via_current_limit_a | float | default 1.0 A; flags vias above it |
| thermal | map | electro-thermal on/off, ambient, airflow, limits |
| ac | map | PDN sweep settings |
| aggressors / victims | list | coupled-noise setup |
| noise | map | noise solver settings |
| html_report / report_format | bool / str | report output |

## PinRef

Every pin selection has the same shape:

~~~yaml
ref: U1
net: VBAT
pins: ['11']
~~~

ref is the footprint reference, net is the copper net at that pin, pins are
strings (quote them). Some entries allow an empty pins list (for example an
optional ground reference); supply/output/side fields need at least one pin.

## VRM entry

~~~yaml
vrms:
- name: BATTERY
  output: {ref: J3, net: VBAT, pins: ['1']}
  voltage: 3.6
  kind: source            # source | ldo | smps | isolated
  efficiency: 0.9         # smps/ldo input current
  quiescent_a: 0.0
  input: null             # required for ldo/smps
  sense: null
  ground: {ref: J3, net: BATT_N, pins: ['2']}
  input_ground: null
  ground_sense: null
  phases: []
  current_limit_a: null
  dropout_v: 0.0
  vin_min: null
  vin_max: null
  acc_min: null
  acc_max: null
  load_line_mohm: 0.0
  bandwidth_khz: 50.0
~~~

- kind source is an ideal supply (battery, bench supply, unmodelled regulator).
- ldo and smps require input; efficiency/quiescent/vin range/dropout are used
  to work out input current and operating range.
- phases is a list of additional phase PinRefs for multiphase converters.
- sense and ground_sense model remote sense; mesh_sense/sense_points refine it.

## Load entry

~~~yaml
loads:
- name: SA518 TX 1W
  supply: {ref: U1, net: VBAT, pins: ['11']}
  current: 0.9
  ground: {ref: U1, net: GND, pins: ['8', '9']}
  tol_min: 3.3
  tol_max: 5.0
  tol_pct: false
  dc_tol_min: null
  dc_tol_max: null
  ac_tol_min: null
  ac_tol_max: null
  groups: []
~~~

Current is amps (per load; split across pins or groups). tol_min/tol_max are
the absolute voltage window that produces PASS/FAIL; tol_pct switches to
percent, dc_/ac_ variants can override for each analysis. groups lets a part
split current by pin group.

## Series link entry

~~~yaml
links:
- name: U6 FET1 (discharge)
  side_a: {ref: U6, net: BATT_N, pins: ['1']}
  side_b: {ref: U6, net: PROT_D, pins: ['2', '5']}
  resistance: 0.03        # ohm
  esl_h: null
  spice: null             # path to a SPICE model, optional
~~~

Both sides must be selected power nets. resistance is the DC value; spice adds
AC behaviour. more_sides is for parts with more than two terminals.

## Nets and capacitors

- nets: null keeps the GUI's power selection; a list pins it explicitly.
- excluded_nets removes nets from that selection.
- caps: AC capacitor models (value, ESR/ESL, part) used by the PDN sweep. The
  GUI fills them from the board; edit only with the part data in hand.
- probes/packages: optional overrides; leave as [] unless needed.

## Settings that change the answer

| Key | Default | Effect |
|---|---|---|
| max_edge_mm | 0.5 | FEA mesh size; smaller = more accurate and slower |
| min_angle_deg | 28 | mesh quality |
| via_rules | plating per via kind | via resistance; get plating from the fab |
| rho_ohm_mm | 1.724e-05 | copper resistivity |
| tcr_per_c | 0.00393 | temperature coefficient (thermal on) |
| tol / max_iter | 1e-10 / 2000 | solver |
| via_current_limit_a | 1.0 | via current flag threshold |

## Thermal block

enabled: false by default. When enabled: ambient_c, airflow_m_s, iterations,
component_heat, max_temp_c, max_rise_c. Electro-thermal couples loss back into
resistivity; it is a model, not a chamber.

## AC and noise blocks

ac: f_start_hz/f_stop_hz, points_per_decade, rail/ground, loss_tangent,
default_er, dc_bias, mfg_tolerance, aging, temperature. noise: aggressor,
victims, f_max_hz, max_harmonics, window/segment, scan settings. Leave the
defaults unless the question needs a specific sweep or aggressor.

## Minimal file

~~~yaml
format_version: 2
nets: [VBAT, GND]
vrms: []
loads: []
links: []
settings:
  max_edge_mm: 0.5
via_current_limit_a: 1.0
~~~

Missing settings fall back to defaults; the template in
examples/setup-template.yml carries the full default block.

## Validate before running

~~~bash
python3 ~/.claude/skills/kipi/scripts/validate_setup.py BOARD.kipi-setup.yml \
    --snapshot BOARD.kipi.json.gz
~~~

It checks types, PinRef shape, pin strings, VRM kind/input, tolerance order,
and (with a snapshot) that every ref/net/pin exists and the pin is on the
stated net.
