# Physics sources: impedance, current, via stubs, thermal, clearance

Every formula the judge computes, where it comes from, how good it is, and where
the judge refuses to use it. The same keys, with links, DOIs and how each source
was read, are in `scripts/evidence.json`. Nothing here replaces a field solver,
an impedance coupon or a thermal measurement.

"Own check" marks a comparison made for this skill with a 2-D quasi-static field
solver (about 1 %). It is a check, not a publication.

## Impedance of one track (R08)

### Microstrip: Hammerstad and Jensen 1980 [HJ80]

~~~text
u = w/h
Z(u)  = 376.73/(2 pi) * ln[ f(u)/u + sqrt(1 + (2/u)^2) ],  f(u) = 6 + (2 pi - 6) exp[-(30.666/u)^0.7528]
Ee(u) = (Er+1)/2 + (Er-1)/2 * (1 + 10/u)^(-a b)
a = 1 + ln[(u^4 + (u/52)^2)/(u^4 + 0.432)]/49 + ln[1 + (u/18.1)^3]/18.7
b = 0.564 * [(Er - 0.9)/(Er + 3)]^0.053
Z0 = Z(u) / sqrt(Ee(u)), with u widened for the copper thickness
~~~

A conference paper; the equations were read in the Qucs technical papers. Stated
error: Ee within 0.2 %, Z within 0.03 %. Tested against published values:
49.14 ohm for 3.00 mm on 1.55 mm at Er 4.413 (scikit-rf), 50 ohm for u = 2.056
at Er 4 (Steer).

The short formula 87/sqrt(Er+1.41) * ln(5.98h/(0.8w+t)) [SNLA035] is no longer
used: against Hammerstad-Jensen it is off by -21 to +6 % for w/h 0.1 to 3, so it
is not "conservative".

### Stripline: Wheeler 1978 [WHEELER78]

Wheeler's finite-thickness form, once for each side (spacing 2h1 + t and
2h2 + t), then both halves in parallel: Z0 = 2 Z1 Z2/(Z1 + Z2). An off-centre
layer reads 0 to 7 % high (own check). Treating it as centred, as this skill did
before, was up to 35 % high. The zero-thickness limit reproduces the exact table
in Rautio, IEEE Trans. MTT 42(11), 1994.

### GND beside the track: Ghione and Naldi 1987 [GHIONE87]

~~~text
a = w/2, b = w/2 + gap, k = a/b, k1 = tanh(pi a/2h)/tanh(pi b/2h)
q = [K(k1)/K(k1')] / [K(k)/K(k')],  Ee = (1 + Er q)/(1 + q)
Z0 = 60 pi / ( sqrt(Ee) * [K(k)/K(k') + K(k1)/K(k1')] )
~~~

The judge measures the gap to the filled GND pour on both sides and takes the
lower of this and the microstrip value. Zero copper thickness: 35 um copper
lowers the real value by 3 to 5 ohm (own check). Example: 1.0 mm wide, GND at
0.15 mm, on 1.5 mm FR4 is about 50 ohm; without the GND about 84 ohm.

## Impedance of a pair (G07) [SNLA035]

~~~text
microstrip: Zdiff = 2 Z0 (1 - 0.48  exp(-0.96 s/h))
stripline:  Zdiff = 2 Z0 (1 - 0.374 exp(-2.9  s/b))
~~~

s is the edge gap, h the height, b the plane spacing. A vendor note (National
AN-905, now TI), not a paper, and by its own words empirical with errors up to
about 10 %. TI SLYP173 p13 prints 0.347, a digit swap. The judge gives **no
Zdiff** below s/h = 0.5, below s/b = 0.4, or when one plane is more than twice as
far as the other, because the formula then reads up to 16 % high (own check). The
pair is then named under "Not judged". GND beside the pair is ignored and lowers
the real value.

## Current (P01, P06, P08) [ECSS, JOUPPI]

~~~text
I = 0.0756 dT^0.4375 * (1550 A_mm2)^(0.5 dT^0.0301)
~~~

ECSS-Q-ST-70-12C annex D.2, a curve fit of IPC-2152 figure 5-14, valid to 30 A
and 100 C rise. That figure is for **vacuum**: in still air a board carries about
10 to 15 % more, so the result is on the safe side. ECSS adds that boards under
1.8 mm run warmer (20 % more rise) and asks for 10 % less on external
conductors; neither is applied. It accepts the model only for boards thicker than
1.5 mm and larger than 75 x 75 mm. The report says so when the board is smaller.

| Width, 35 um, 10 C rise | 0.25 | 0.5 | 1.0 | 2.0 mm |
|---|---|---|---|---|
| Fit used here | 0.84 | 1.21 | 1.76 | 2.55 A |

- Internal and external tracks run at about the same temperature. The old
  IPC-2221 internal chart is the external chart divided by two, not a separate
  measurement (Jouppi).
- Tracks less than 25 mm apart count as parallel conductors. Two at a few mils,
  each designed for 10 C, reach about 18 C (Jouppi). P06 rates them together.
- A via is rated as a track with the area of its barrel: pi (d + t) t, with d the
  finished hole. Plating t is 18 um, JLCPCB's stated average. A 0.3 mm via then
  carries about 1.2 A at 10 C. A via joined to wide copper runs cooler.

## Via inductance (R12) [GOLDFARB91]

L[nH] = 0.2 [h ln((h + sqrt(r^2 + h^2))/r) + 1.5 (r - sqrt(r^2 + h^2))], mm. A 0.3 mm
via through 1.6 mm is 0.54 nH: 8.5 ohm at 2.5 GHz.

## Via stub (G08) [KUSHTA03, SIMONOVICH11, AP8204]

f = c / (4 L sqrt(Er)). The trigger is Polar's rule: L in mil below 300 divided by
Gb/s, which is 7.62 mm divided by Gb/s. Measured resonances sat lower than the
formula: 0.70 of it on a DesignCon 2025 board (13.5 GHz measured, pp. 1408-1409;
the 19.3 GHz was computed here from its stackup) and 0.75 on Simonovich's.
Both are thick boards with many planes; thin boards shift less.

## Thermal copper (P05) [SNVA419]

A[cm2] = 500 / (dT/P - theta_JC), TI AN-2020 eq. 10: natural convection at
10 W/m2K, **both faces already counted**. The judge therefore compares it with the
mean of the two faces, inside a square of four times that area around the part.
TI's 15.29 cm2 per watt at 40 C is the same formula with theta_JC = 7.3 C/W. It
is calculated, not measured. A rough estimate: inner planes, airflow and heat
through the leads are ignored. The heat path is the net of the pad that is at least
1.5 times the middle pad size (screening). When all pads are alike, as on a
SOT-23-5, it is the net with most copper around the part, the finding says so, and
it is never above medium; the data sheet names the real pin.

Thermal via: R = L / (4 W/cmK * pi (ro^2 - ri^2)), eq. 15. An 8 mil via plated
shut is about 128 C/W, sixteen of them 8 C/W; a 4x4 array of 12 mil vias with
0.5 oz plating is 16.3 C/W.

## Clearance against voltage (V01) [IPC-2221B]

| dV (V, DC or AC peak) | Internal (mm) | External, uncoated (mm) |
|---|---|---|
| 0-30 | 0.05 | 0.10 |
| 31-50 | 0.10 | 0.60 |
| 51-100 | 0.10 | 0.60 |
| 101-150 | 0.20 | 0.60 |
| 151-170 | 0.20 | 1.25 |
| 171-250 | 0.20 | 1.25 |
| 251-300 | 0.20 | 1.25 |
| 301-500 | 0.25 | 2.50 |
| each volt above 500 | + 0.0025 | + 0.005 |

Table 6-1, read second-hand, valid below 3050 m. Using the uncoated column for
masked copper is on the safe side. IPC-2221C (December 2023) replaced this
revision and changed the table; its text was not read. It is not a safety
standard: for mains, use the safety standard of the product. The judge
compares tracks only, for pairs of 31 V and more that you declare.

## What still needs a solver or the bench

- Impedance: a 2-D solver or the fab's coupon (JLCPCB offers +/-10 %).
- Loss: a solver or a VNA; none of these formulas know Df or roughness.
- Thermal: a simulation or a measurement; airflow and enclosure dominate.
- PDN: an impedance analyzer, or a model in kipi.

Further reading, resolved through Crossref, not read and not used in a formula:
Poh, Chew and Kong 1981 (doi:10.1109/TMTT.1981.1130310), Young and Murphy 1990
(doi:10.1109/33.62561), Cohn 1955 on coupled stripline
(doi:10.1109/TMTT.1955.1124973), Shen, Wang and Blaabjerg on via thermal
resistance (doi:10.1016/j.microrel.2018.07.028, doi:10.1109/TPEL.2019.2915029),
and Therminic 2020 (doi:10.1109/Therminic49743.2020.9420502, a conference paper).

## How to cite in a report

"Z0 about 38 ohm (Hammerstad-Jensen, 0.60 mm on 0.21 mm, Er 4.4); confirm with the
fab's coupon." Give the formula, the inputs and what would confirm it. Never
present a result of this file as measured.
