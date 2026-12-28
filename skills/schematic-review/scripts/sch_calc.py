#!/usr/bin/env python3
"""Schematic numbers. Every result names the source of its formula or limit.

    python sch_calc.py pullup  --vdd 3.3 --cap 200p --mode fast --ohm 4.7k   # I2C pull-up
    python sch_calc.py inrush  --cap 47u --volt 3.3 --time 1m --max 0.5      # current into empty capacitors
    python sch_calc.py holdup  --cap 220u --from 5 --to 4 --amp 0.1 --need 3m # time after the power is gone
    python sch_calc.py crystal --mhz 8 --esr 80 --c0 7p --cl 10p --gm 25m    # will it start?
    python sch_calc.py caps    --cl 15p --stray 5p                           # crystal load capacitors
    python sch_calc.py gate    --vth 1 --cgd 100p --slew 1M --ohm 10k        # gate resistor (slew in V/s)
    python sch_calc.py riso    --fc 1M --load 1n                             # resistor between op-amp and cable

Values take p, n, u, m, k and M. --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced or given limit is broken, 2 = the input makes no sense.
Pages and links: references/schematic-method.md. Estimates, not a simulation.
"""
import argparse
import json
import math
import sys

SOURCES = {
    "UM10204": "NXP UM10204, I2C-bus specification, rev 7.0, 2021",
    "SLVA689": "TI SLVA689A, I2C Bus Pullup Resistor Calculation",
    "SCBA004": "TI SCBA004E, Implications of Slow or Floating CMOS Inputs",
    "SLUA618": "TI SLUA618A, Fundamentals of MOSFET and IGBT Gate Driver Circuits",
    "AN2867": "ST AN2867 rev 25, Oscillator design guide",
    "AN5225": "ST AN5225 rev 7, Introduction to USB Type-C",
    "SLVA670": "TI SLVA670A, Managing Inrush Current",
    "SLVS490": "TI SLVS490K, TPS206x datasheet",
    "SLYT858": "TI SLYT858, Basic operational amplifier stability, ADJ 3Q 2024",
    "SLOA020": "TI SLOA020A, Stability Analysis of Voltage-Feedback Op Amps",
    "SCDA015": "TI SCDA015, Powered-Off Protection Signal Switches",
    "MCHPIO": "Microchip, 8-bit MCU design checklist, 1.3 Power through I/O",
    "TESUPP": "TE Connectivity, Relay Coil Suppression with DC Relays",
    "TELIFE": "TE Connectivity, Coil Suppression Can Reduce Relay Life",
    "SLYT194": "TI SLYT194, Stability analysis of LDO regulators with a PMOS pass element",
    "SLVA115": "TI SLVA115A, ESR, Stability, and the LDO Regulator",
    "SLVA139": "TI SLVA139, Reverse Current/Battery Protection Circuits",
    "VISHAY45263": "Vishay 45263, Time-Dependent Capacitance Drift of X7R MLCCs",
    "AN4661": "ST AN4661 rev 5, STM32F7 hardware development",
    "TYPEDSCH": "Garza and Swanson, TypedSchematics, arXiv:2509.14576",
}

# UM10204 p44 table 10: longest rise time; p43: sink current and low level
I2C = {"standard": (1000e-9, 400e-12), "fast": (300e-9, 400e-12), "fastplus": (120e-9, 550e-12)}
GAIN_MARGIN = 5.0   # AN2867 p13


def pos(**values):
    for name, v in values.items():
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
            raise ValueError("%s must be a number above zero" % name)


def pullup(vdd, cap, mode="fast"):
    """Smallest and largest pull-up. Smallest: the pin must still reach the low level (SLVA689 p3 eq 1)."""
    pos(vdd=vdd, cap=cap)
    rise, cap_max = I2C[mode]
    low, amp = (0.4, 3e-3) if vdd > 2 else (0.2 * vdd, 2e-3)
    if mode == "fastplus" and vdd > 2:
        amp = 20e-3                                     # UM10204 p43: Fast-mode Plus sinks 20 mA
    return {"r_min": (vdd - low) / amp, "r_max": rise / (0.8473 * cap), "cap_max": cap_max}


def inrush(cap, volt, time):
    pos(cap=cap, volt=volt, time=time)
    return cap * volt / time


def holdup(cap, v_from, v_to, amp):
    """The same I = C dV/dt, for a constant current: how long the capacitors carry the load."""
    pos(cap=cap, v_from=v_from, v_to=v_to, amp=amp)
    if v_to >= v_from:
        raise ValueError("the end voltage must be below the start voltage")
    return cap * (v_from - v_to) / amp


def crystal(hz, esr, c0, cl, gm=None):
    pos(hz=hz, esr=esr, c0=c0, cl=cl)
    crit = 4 * esr * (2 * math.pi * hz) ** 2 * (c0 + cl) ** 2
    if gm is not None:
        pos(gm=gm)
    return {"gm_crit": crit, "margin": gm / crit if gm else None}


def crystal_caps(cl, stray):
    pos(cl=cl, stray=stray)
    if cl <= stray:
        raise ValueError("the stray capacitance alone is already more than the crystal wants")
    return 2 * (cl - stray)


def gate_resistor(vth, cgd, slew):
    pos(vth=vth, cgd=cgd, slew=slew)
    return vth / (cgd * slew)


def riso(f_cross, load):
    pos(fc=f_cross, load=load)
    return 1 / (2 * math.pi * f_cross * load)


def esr_zero(esr, cap):
    pos(esr=esr, cap=cap)
    return 1 / (2 * math.pi * esr * cap)


def number(text):
    text = text.strip()
    scale = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}
    try:
        return float(text[:-1]) * scale[text[-1]] if text and text[-1] in scale else float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("%r is not a number" % text)


def show(v, unit):
    for scale, letter in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")):
        if abs(v) >= scale:
            return "%.3g %s%s" % (v / scale, letter, unit)
    return "%.3g %s" % (v, unit)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="what", required=True)

    def cmd(name, need, extra=()):
        p = sub.add_parser(name)
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS)
        for n in need:
            p.add_argument("--" + n, dest=n + "_", type=number, required=True)
        for n in extra:
            p.add_argument("--" + n, dest=n + "_", type=number)
        return p

    cmd("pullup", ("vdd", "cap"), ("ohm",)).add_argument("--mode", choices=sorted(I2C), default="fast")
    cmd("inrush", ("cap", "volt", "time"), ("max",))
    cmd("holdup", ("cap", "from", "to", "amp"), ("need",))
    cmd("crystal", ("mhz", "esr", "c0", "cl"), ("gm",))
    cmd("caps", ("cl", "stray"))
    cmd("gate", ("vth", "cgd", "slew"), ("ohm",))
    cmd("riso", ("fc", "load"))
    a = ap.parse_args(argv)
    lines, bad = [], []
    try:
        if a.what == "pullup":
            out = pullup(a.vdd_, a.cap_, a.mode)
            lines.append("allowed %s to %s  [SLVA689 p3; UM10204 p43-44, p50]" % (show(out["r_min"], "ohm"), show(out["r_max"], "ohm")))
            if out["r_min"] > out["r_max"]:
                bad.append("no resistor fits: the bus has too much capacitance for this mode [SLVA689 p3]")
            if a.cap_ > out["cap_max"]:
                bad.append("more than the %s the mode allows [UM10204 p44]" % show(out["cap_max"], "F"))
            if a.ohm_ is not None:
                pos(ohm=a.ohm_)
                if a.ohm_ < out["r_min"]:
                    bad.append("%s is too strong: the pins may not reach a low level [SLVA689 p3]" % show(a.ohm_, "ohm"))
                if a.ohm_ > out["r_max"]:
                    bad.append("%s is too weak: the edge is slower than the mode allows [SLVA689 p3]" % show(a.ohm_, "ohm"))
        elif a.what == "inrush":
            out = {"amp": inrush(a.cap_, a.volt_, a.time_)}
            lines.append("%s while the rail rises  [SLVA670 p2]" % show(out["amp"], "A"))
            if a.max_ is not None and out["amp"] > a.max_:
                bad.append("more than the %s given as the limit" % show(a.max_, "A"))
        elif a.what == "holdup":
            out = {"second": holdup(a.cap_, a.from_, a.to_, a.amp_)}
            lines.append("%s  [SLVA670 p2, the same equation; constant current]" % show(out["second"], "s"))
            lines.append("use the capacitance at the working voltage, not the printed one  [VISHAY45263 p4]")
            if a.need_ is not None and out["second"] < a.need_:
                bad.append("shorter than the %s that is needed" % show(a.need_, "s"))
        elif a.what == "crystal":
            out = crystal(a.mhz_ * 1e6, a.esr_, a.c0_, a.cl_, a.gm_)
            lines.append("critical transconductance %s  [AN2867 p13]" % show(out["gm_crit"], "A/V"))
            if out["margin"]:
                lines.append("gain margin %.3g" % out["margin"])
                if out["margin"] < GAIN_MARGIN:
                    bad.append("below 5: a start is not guaranteed [AN2867 p13-14]")
        elif a.what == "caps":
            out = {"each_f": crystal_caps(a.cl_, a.stray_)}
            lines.append("two equal capacitors of %s  [AN2867 p13]" % show(out["each_f"], "F"))
        elif a.what == "gate":
            out = {"ohm_max": gate_resistor(a.vth_, a.cgd_, a.slew_)}
            lines.append("gate to source at most %s  [SLUA618 p21 eq 20]" % show(out["ohm_max"], "ohm"))
            if a.ohm_ is not None and a.ohm_ > out["ohm_max"]:
                bad.append("%s can let the MOSFET turn on by itself at power up [SLUA618 p21]" % show(a.ohm_, "ohm"))
        else:
            out = {"ohm_min": riso(a.fc_, a.load_)}
            lines.append("at least %s; fc = where the LOADED open-loop gain is 0 dB  [SLYT858 p4]" % show(out["ohm_min"], "ohm"))
    except ValueError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    if a.json:
        print(json.dumps(dict(out, problems=bad)))
    else:
        print("\n".join(lines + ["! " + b for b in bad]))
        keys = sorted(k for k in SOURCES if any(k in x for x in lines + bad))
        print("\n".join("  %s: %s" % (k, SOURCES[k]) for k in keys))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
