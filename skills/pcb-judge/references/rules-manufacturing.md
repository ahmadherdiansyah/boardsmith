# Manufacturing and mechanical rules

These are the checks that decide whether the board can be built reliably, not
whether it works electrically. DRC is the authority; the script adds geometry
KiCad's default rules do not cover.

Drill/pad by IPC class, via current capacity, backdrilling and plane hot spots
are covered in `rules-highspeed.md` (HS p86, p106-110). Test points/DFT,
panelisation, fiducials, fab and assembly data are in `rules-dfm-assembly.md`
(HH p44-106, BAC p26-31).

## What good looks like

1. **Copper to edge:** 0.25 mm inside a routed edge is PCBWay's normal process and
   0.20 mm the minimum of both fabs; a V-cut edge needs 0.40 mm at JLCPCB.
2. **Annular ring:** JLCPCB at 1 oz recommends 0.25 mm on two layers and 0.20 mm
   on more, with absolute minimums of 0.18 and 0.15 mm. Heavier copper needs more.
3. **Drill:** both fabs start at 0.15 mm; below 0.20 mm costs extra at PCBWay.
   Board thickness over drill: 8:1 is a normal process, 10:1 the hard one; ECSS
   asks for 7:1.
4. **Solder mask:** no slivers between pads; mask openings must not bridge
   nets (DRC checks this).
5. **Silkscreen:** 0.15 mm from pads; the fab clips what is closer, which can cost
   a polarity mark. Lines at least 0.15 mm, text 1.0 mm high (JLCPCB).
6. **Courtyards:** no overlap on the same side; pick-and-place clearance.
   KiCad boards are compared by their real courtyard polygons. EasyEDA files have
   none, so boxes around the body outline are used and only reported as info.
7. **Mechanical:** mounting holes clear of copper, fiducials for assembly,
   panelisation rails if the fab panels it, thermal relief on plane-connected
   pads that need hand soldering.

## How the script judges

Thresholds, severities and the source of each: `rule-index.md`.

- **S07 and S13** measure the drawn ring, before the fab's drill tolerance.
- **S14** knows the copper weight from the stackup, else it assumes 1 oz.
- **S15** groups same-net pads through tracks, vias and filled pours. It counts pads
  only, so loose track pieces, which KiCad's DRC counts too, are left out; nets
  whose pour is not filled are named and not judged.
- **M05** covers 0603 and smaller. A test with 0805 and 1206 parts, one pad on a
  2 oz plane, gave no tombstones at all [LENTZ21].
- **M06** skips nets that carry 1 A or more, where solid copper is wanted.
- **M07** matters for a bed-of-nails fixture.
- **M08** takes the largest pan head (ISO 7045) of the metric screw that fits the
  hole, plus 0.5 mm. A washer needs more.
- **M09**: unfilled vias in pads raise voiding; filled and capped ones matched
  flat pads [SHEA]. JLCPCB fills and caps by default from six layers up.

## Fab capability is a question, not an assumption

The S numbers were read on the JLCPCB and PCBWay capability pages on 2026-12-24.
They change, and they depend on layers, copper weight and price. Open the page of
the fab that will build the board, and put its numbers in the rules file.

## Checklist

- [ ] Outline closed, size and layer count as intended
- [ ] Copper >= 0.25 mm from a routed edge, >= 0.40 mm from a V-cut
- [ ] Vias within the fab's annular-ring, drill and aspect-ratio capability
- [ ] No open via in a solder pad; no track under a screw head
- [ ] Zones refilled before the file is judged or plotted
- [ ] No solder-mask bridge, DRC clean on mask
- [ ] Silkscreen off pads, readable
- [ ] Courtyards clear, assembly can place the parts
- [ ] Mounting holes and fiducials present where the mechanical design needs them
