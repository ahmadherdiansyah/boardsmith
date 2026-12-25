# Fabrication note template (stackup + impedance)

Copy into the fabrication drawing or a readme next to the Gerbers. Replace
everything in angle brackets.

~~~text
STACKUP AND CONTROLLED IMPEDANCE
Board: <name> rev <rev>   Material: <FR4 / low-loss>   Thickness: <1.6> mm +/- 10%
Layer count: <4>   Copper: <1 oz outer / 0.5 oz inner>   Surface finish: <ENIG / HASL>

Stackup (top to bottom):
  F.Cu      <0.035> mm copper
  prepreg   <0.2104> mm  Er <4.4>  <material>
  In1.Cu    <0.0152> mm copper
  core      <1.065> mm   Er <4.6>  <material>
  In2.Cu    <0.0152> mm copper
  prepreg   <0.2104> mm  Er <4.4>  <material>
  B.Cu      <0.035> mm copper

Controlled impedance:
  Single-ended 50 ohm +/- <10>%: <layer>, width <0.35> mm
  Differential 90 ohm +/- <10>%: <layer>, width <0.25> mm, gap <0.14> mm
  Differential 100 ohm +/- <10>%: <layer>, width <w> mm, gap <s> mm

Coupon: TDR coupon on the same panel and stackup for each structure.
Acceptance: measured impedance within the tolerance above; report the coupon
location and the measurement.
Note: confirm the stackup and widths with your impedance calculator before
build; the values above are design targets, not a guarantee.
~~~

Keep the note with the fabrication package. If the fab proposes a different
build, re-run the calculator with its numbers before accepting.
