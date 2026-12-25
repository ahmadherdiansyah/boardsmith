# Power block rules

Applies to rails, battery paths, switch nodes, PA drain feeds and every net in
the `Power` / `PA_Power` netclasses. Control and sense lines that match a
power name by accident (`PA_DRAIN_EN`, `PACK_NTC`) are excluded.

For target impedance, capacitor anti-resonance, plane-pair capacitance, PGND
via count and die-to-VRM measurement, read the PDN sections of
`rules-highspeed.md` (HS p63-75; DC p1052-1078 for the PDN, p1122-1142 for PGND vias).

## What good looks like

1. **Small hot loop.** For a buck/boost the input capacitor, the high-side
   switch and the return path form a loop. Keep it under a few mm, on one
   layer, with no via in the loop. This matters more than the capacitor value.
2. **Local decoupling.** A capacitor per supply pin, within 5 mm (TI p23), same
   side, no via between capacitor and pin. How much the distance matters depends
   on the planes: with power and ground at most 0.3 to 0.5 mm apart, low
   inductance of the connection counts and the place hardly does; with 0.75 mm or
   more, sit next to the pin [HUBING95, FAN01, LEARNEMC-PDN]. In one measured
   board, narrow trace added 4 to 5 nH per cm (DC p1069). Values come from the
   chip's data sheet.
3. **Ampacity.** At 10 C rise on 35 um copper: 0.25 mm 0.84 A, 0.5 mm 1.2 A,
   1.0 mm 1.8 A, 2.0 mm 2.6 A [ECSS]. The curve is for vacuum, so still air gives
   10 to 15 % more. Inner and outer tracks run about equally warm. Tracks less
   than 25 mm apart heat each other: two designed for 10 C reach about 18 C at
   a few mils [JOUPPI]. Connectors, bundles and hot enclosures lower all of this.
4. **Vias carry current too.** A 0.3 mm via is about 1.2 A at 10 C rise
   (`physics-sources.md`). Use several and leave margin: the worst one in a field
   of 190 carried 1.7x the average (DC p982-988).
5. **Plane beats trace.** Above ~0.5 A use a pour/plane, and never let the
   pour neck to a thin channel at a connector.
6. **LDO thermal.** P = (Vin - Vout) x I. With a SOT-23 LDO at 0.5 W, the
   junction is already hot; check theta-JA and copper area, or use a buck.
7. **Battery path.** Fuse/TVS/reverse-polarity protection in the right order;
   Kelvin sense at the battery pins; no logic return sharing the pack current.
8. **PA drain.** Wide, short, bulk cap close, and its return current must not
   cross the MCU ground. Check the current against the PA datasheet, not the
   module's marketing page.

## Voltage spacing

Clearance is not only a netclass value: IPC-2221B asks 0.6 mm between uncoated
outer conductors from 31 V, 1.25 mm from 151 V and 2.5 mm from 301 V (DC or AC
peak, below 3050 m). It is not a safety standard; mains needs the product's own.
Declare rails with
`--voltage NET=V`; V01 checks track-to-track distance for pairs at least 31 V
apart. Pads and vias remain DRC's job.

## How the script judges

Thresholds, severities and the source of each: `rule-index.md`.

Expected currents come from `power.current_a` in the rules file or from
`--current NET=A`. Without one, no ampacity is judged. Take them from the data
sheets.

## Thermal budget (rule of thumb)

With only board copper and still air, TI AN-2020 eq. 10 gives
A(cm2) = 500 / (dT/P - theta_JC) with copper on both faces: 12.5 cm2 per watt at
40 C rise for a part with theta_JC near 0, 15.3 with 7.3 C/W. A 5 W amplifier
needs a heatsink, airflow or a different package at that rise. Thermal vias are
parallel resistances: an 8 mil via plated shut is about 128 C/W.
`--thermal REF=P[:theta_JC[:dT]]` compares this with the same-net copper around
the part and shows the rise it estimates (`physics-sources.md`). It is not a
simulation. Whether an exposed pad needs vias (P09) depends on that heat, and the
data sheet's land pattern decides [SLUA271].

## Verify against the design

- **Rail current:** sum of datasheet maxima for the loads, plus margin.
- **Regulator limits:** switch current limit, inductor saturation, thermal.
- **Charger:** battery chemistry (2S vs 1S gauge), charge current, NTC.
- **PA:** drain voltage/current and pulse duty from its datasheet.
- **Protection:** TVS reverse standoff and clamp, fuse I2t.

## Checklist

- [ ] Hot loop is small, one layer, no via
- [ ] Every supply pin has a local cap within 5 mm on the same side
- [ ] Rail width matches current with margin, including via count
- [ ] High-current nets have a pour, with no thin neck at the connector
- [ ] LDO/buck thermal budget is calculated, not assumed; exposed pads have vias
- [ ] Feedback taken from the output capacitor, away from SW and the inductor
- [ ] Battery path protected and Kelvin-sensed
- [ ] PA drain short/wide with bulk cap, return separate from logic
