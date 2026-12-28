# Motor and load drive: rules, formulas and sources

Citations: `[KEY pN]` is page N of the PDF, counted from its first page. Keys and links are in the
Sources table. Only pages that were really read are cited. A line without a key is plain physics or
arithmetic and says so.

## Current and heat

| Rule | Source |
|---|---|
| Back-EMF limits the current only while the motor turns; start and stall need regulation or a larger driver | [DRV8870 p9-10] |
| A headline current is often a peak for part of a second | [DRV8870 p10] |
| A driver is limited by heat, by its overcurrent protection, by its silicon and by the PCB: the lowest counts | [SLVA505 p2-3] |
| Heat = RMS current squared x (high side + low side), with the hot RDS(on) | [DRV8870 p12] [DRV8870 p16] |
| Thermal vias of 8 mil hole and 20 mil pad, connected without thermal relief | [SLVA505 p5] [SLVA959 p10-11] |

## Supply

| Rule | Source |
|---|---|
| Bulk capacitor at the driver. TI's rule of thumb: 2 uF per watt, with a large spread; start with a few of 100 to 330 uF plus a few of 1 to 2.2 uF | [SLVAF66 p12] |
| Rate it above the supply: the motor sends energy back | [DRV8870 p14] |
| A 10 uF 10 V ceramic keeps 1 to 3 uF at 10 V | [SLVAF66 p12] |
| Low ESR, above 10 uF, where the power enters the board | [SLVA959 p19] |
| One design survived 48 V 20 A but was damaged again and again at 30 A by inductive spikes | [SLVAF66 p3] |

## Sense resistor

| Rule | Source |
|---|---|
| Check its power at the RMS current; several in parallel spread the heat | [DRV8870 p12] |
| 20 A in 1 mohm gives only 20 mV: route it as a pair from the pads (Kelvin) | [SLVA959 p32-34] |
| About 1 nF at the sense pins | [SLVA959 p22] |

## MOSFET and gate

| Rule | Source |
|---|---|
| Start with 100 to 300 ns of switching time | [SLVAF66 p10] |
| Put a 0 ohm place in series with every gate; one resistor per parallel MOSFET | [SLVAF66 p9] [SLVAF66 p16] |
| Gate tracks at least 20 mil wide on 1 oz copper, short, no right angles | [SLVA959 p16] |
| The driver's bypass capacitor right at the driver | [SLUA618 p16] |
| A fast edge can pull a gate up through its Miller capacitance: strong pull-down | [SLUA618 p21-22] [SLVA714 p17] |
| Dead time between the two switches of a leg | [SLVA714 p15] |
| Fast wide-bandgap parts can oscillate through stray inductance: shorten the gate loop, add gate resistance | [LEMMON p7] [LEMMON p11] |
| Snubber close to the MOSFET, on the same layer | [SLVAF66 p13] |
| Shorten the loop before adding a snubber: placement alone took 25 V down to 20 V | [SLPA010 p8] |
| Bootstrap: 0 ohm charged too fast in one case, 2.2 ohm cured it | [SLUA887 p7] |
| Bootstrap diode: fast or Schottky | [SLUA887 p4] |

## Formulas

| Command | Formula | Source |
|---|---|---|
| stall | V/R of the winding | Ohm's law |
| driver | P = I^2 RDS; Tj = Ta + P theta | [DRV8870 p12] [DRV8870 p16] |
| trip | I = Vref/(gain x R); P = I^2 R | [DRV8870 p9] [DRV8870 p12] |
| gate | I = Qgd/t; average = Qg n f; P = Vdrv x average | [SLVAF66 p10] [SLVA714 p6-7] [SLUA618 p12] |
| fet | I^2 RDS D + V I (ton + toff)/2 f | [SLUA618 p13-14] |
| turnon | Rmax = (Vth - 0.007 (Tj - 25))/(Cgd dV/dt) | [SLUA618 p22] |
| bootstrap | C = 10 Qg/(Vdd - Vf); supply 10 C; peak = (Vdd - Vf)/R; tau = R C/D | [SLUA887 p3-6] |
| snubber | L = 1/((2 pi f)^2 C); R = 1/(4 pi f C); C 0.5 to 2 x | [SLPA010 p12] |
| pump | V = sqrt(V0^2 + 2 E/C), E = L I^2/2 | energy balance |

`snubber` counts the heat of charging and discharging (C V^2 f). SLPA010 p12 gives C V^2 f/2, one of
the two. The self-check integrates the resistor's heat over a full period and gets C V^2.

## Sources

| Key | Source | Kind | Link |
|---|---|---|---|
| DRV8870 | TI SLVSCY8B, DRV8870 datasheet, 2016 | datasheet | https://www.ti.com/lit/ds/symlink/drv8870.pdf |
| SLVA505 | TI SLVA505A, Understanding Motor Driver Current Ratings | manufacturer | https://www.ti.com/lit/pdf/slva505 |
| SLVAF66 | TI SLVAF66, System Design Considerations for High-Power Motor Driver Applications, 2021 | manufacturer | https://www.ti.com/lit/pdf/slvaf66 |
| SLVA714 | TI SLVA714D, Understanding Smart Gate Drive | manufacturer | https://www.ti.com/lit/pdf/slva714 |
| SLVA959 | TI SLVA959B, Best Practices for Board Layout of Motor Drivers | manufacturer | https://www.ti.com/lit/pdf/slva959 |
| SLUA618 | L. Balogh, TI SLUA618A, Fundamentals of MOSFET and IGBT Gate Driver Circuits | manufacturer | https://www.ti.com/lit/pdf/slua618 |
| SLUA887 | TI SLUA887A, Bootstrap Circuitry Selection for Half-Bridge Configurations | manufacturer | https://www.ti.com/lit/pdf/slua887 |
| SLPA010 | TI SLPA010, Ringing Reduction Techniques for NexFET High Performance MOSFETs, 2011 | manufacturer | https://www.ti.com/lit/pdf/slpa010 |
| LEMMON | Lemmon et al., Instability in Half-Bridge Circuits Switched With Wide Band-Gap Transistors, IEEE Transactions on Power Electronics 29(5), 2380-2392, 2014 | journal | https://doi.org/10.1109/TPEL.2013.2273275 |

## Looked for and not readable

- Nexperia AN11160 (RC snubbers) and AN10273 (avalanche): access refused. TI's SLPA010 is used instead.
