# Stackup and impedance method

## Constraints that decide the stackup

- Layer count follows the escape density and the number of reference planes,
  not habit. Every signal layer should have an adjacent plane.
- Symmetry: a symmetric build resists warp. Keep copper weights and dielectric
  thicknesses mirrored around the centre.
- Prepreg: each ply at or below 10 mil, at most a few types; very
  low-resin/high-glass styles (7628, 2116) are harder to laminate and can
  starve resin unless the fab controls it.
- Copper weight: 1 oz (35 um) outer is common; inner layers are often 0.5 oz.
  Heavier copper needs larger etch clearance and changes ampacity.
- Board thickness: 1.6 mm is the default; 0.8/1.0/2.0 mm change the dielectric
  heights and therefore every width.

## Materials

| Material | When | Trade-off |
|---|---|---|
| FR4 | below ~2.5-3 GHz, cost-sensitive | Dk moves with frequency, higher loss |
| Mid-loss (Megtron, Itera) | 5-25 Gbps, servers | cost vs loss/Dk stability |
| Rogers/PTFE | mmWave, low loss | cost, lamination, CTE |
| Polyimide | high temperature, flex | moisture uptake |

Use Dk/Df measured at the operating frequency; for impedance the out-of-plane
Dk is the one that matters. Glass weave affects Dk uniformity and skew on long
straight runs; tight weave is more consistent, and weave orientation matters
most on long lines.

## Formulas and validity

Microstrip (IPC-2141A):

~~~text
Z0 = 87 / sqrt(Er + 1.41) * ln(5.98 h / (0.8 w + t))
~~~

Valid for 0.1 < w/h < 2, t/h < 0.2, 1 < Er < 15. The Hammerstad-Jensen model
(doi:10.1109/MWSYM.1980.1124303) is the accurate reference; IPC-2141 is the
short, auditable form.

Stripline (IPC-2141A):

~~~text
Z0 = 60 / sqrt(Er) * ln(4 b / (0.67 * pi * w * (0.8 + t/w)))
~~~

b is the ground-to-ground spacing (dielectric above + below + trace thickness);
valid for w/b < 0.35.

Differential microstrip approximation:

~~~text
Zdiff ~ 2 * Z0 * (1 - 0.48 * exp(-0.96 * s / h))
~~~

s is the edge-to-edge gap. It assumes loose coupling and a uniform reference;
it is not an IPC formula. For tightly coupled or edge-coupled stripline, use a
2D solver.

Why the forms stop being accurate: solder mask (adds capacitance), copper
roughness (increases loss and inductance), finite plane width, glass weave,
and the launch/via transitions. The coupon measures the real stackup with the
fab process.

## Design sequence

1. Pick layer count and plane assignment.
2. Pick material and copper weights; ask the fab for its standard build.
3. Set dielectric heights to hit the target widths at practical trace/space.
4. Solve width/gap; check the fab minimum feature size.
5. Confirm symmetry, total thickness, and prepreg plies.
6. Write the fab notes and coupon requirement.
7. When the first article arrives, compare its TDR coupon with the design;
   adjust the next build, not the current one.

## Tolerance and coupon

- Typical impedance tolerance is +/-10 percent; some fabs offer +/-5 percent.
- Ask for a TDR coupon on the same panel, same stackup, same widths.
- Record the target, the coupon location, and the acceptance range on the
  fabrication drawing.
- A coupon that passes does not prove every trace on the panel; it proves the
  process is in control.

## Common mistakes

- Quoting a width from a different stackup (Er or h changed).
- Ignoring solder mask on microstrip.
- Using a 50 ohm width for a 90 ohm pair, or vice versa.
- Mixing single-ended and differential targets on the same net class.
- Forgetting that inner-layer stripline needs planes on both sides.
- Asking for +/-5 percent from a fab that only offers +/-10 percent.
