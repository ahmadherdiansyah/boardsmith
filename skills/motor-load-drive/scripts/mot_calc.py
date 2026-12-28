#!/usr/bin/env python3
"""Motor and big-load numbers. Every result names the source of its formula or limit.

    python mot_calc.py stall     --vm 12 --ohm 2 --limit 3.6                       # current when the motor stands still
    python mot_calc.py driver    --amp 0.8 --rds 0.72 --theta 48 --ta 58 --tjmax 150   # chip with MOSFETs inside
    python mot_calc.py trip      --vref 3.3 --ohm 0.15 --gain 10 --rms 1.5         # current limit and sense resistor
    python mot_calc.py gate      --qgd 17n --time 100n --qg 118n --khz 20 --n 6    # gate current
    python mot_calc.py fet       --amp 10 --rds 5m --vds 24 --on 100n --off 100n --khz 20 --theta 40 --tjmax 150
    python mot_calc.py turnon    --vth 1.5 --cgd 100p --slew 1000 --ohm 5 --tj 100 # false turn-on; slew in V/us
    python mot_calc.py bootstrap --qg 44n --vdd 12 --vf 0.6 --ohm 2.2              # high-side supply
    python mot_calc.py snubber   --mhz 100 --pf 500 --v 24 --khz 20                # ringing at the switch node
    python mot_calc.py pump      --l 1m --amp 5 --cap 100u --vm 24 --max 35        # energy that comes back

Values take p, n, u, m, k and M. --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced or given limit is broken, 2 = the input makes no sense.
Pages and links: references/motor-method.md. Estimates, not a simulation.
"""
import argparse
import json
import math
import re
import sys

SOURCES = {
    "DRV8870": "TI SLVSCY8B, DRV8870 datasheet",
    "SLVA505": "TI SLVA505A, Understanding Motor Driver Current Ratings",
    "SLVAF66": "TI SLVAF66, System Design Considerations for High-Power Motor Drivers",
    "SLVA714": "TI SLVA714D, Understanding Smart Gate Drive",
    "SLVA959": "TI SLVA959B, Best Practices for Board Layout of Motor Drivers",
    "SLUA618": "TI SLUA618A, Fundamentals of MOSFET and IGBT Gate Driver Circuits",
    "SLUA887": "TI SLUA887A, Bootstrap Circuitry Selection for Half-Bridge Configurations",
    "SLPA010": "TI SLPA010, Ringing Reduction Techniques for NexFET MOSFETs",
    "LEMMON": "Lemmon et al., IEEE Trans. Power Electron. 29(5), 2014 (journal)",
}


def pos(**values):
    for name, v in values.items():
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0):
            raise ValueError("%s must be a number above zero" % name)


def number(text):
    text = text.strip()
    scale = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "M": 1e6}
    try:
        v = float(text[:-1]) * scale[text[-1]] if text and text[-1] in scale else float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("%r is not a number" % text)
    if not math.isfinite(v):
        raise argparse.ArgumentTypeError("%r is not a usable number" % text)
    return v


def show(v, unit=""):
    if v == 0:
        return "0 " + unit
    for scale, letter in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p")):
        if abs(v) >= scale * 0.9995:
            return "%.3g %s%s" % (v / scale, letter, unit)
    return "%.3g %s" % (v, unit)


def junction(watt, theta, ta, tjmax, out, lines, bad, key):
    if theta is None:
        lines.append("give --theta and --tjmax for the temperature")
        return
    pos(theta=theta)
    out["tj"] = ta + watt * theta
    lines.append("junction %.0f C, if the board matches the one behind theta  [%s]" % (out["tj"], key))
    if tjmax is not None and out["tj"] > tjmax:
        bad.append("above the %.0f C given as the limit" % tjmax)


def stall(vm, ohm, limit=None):
    """Current at start and at stall: no back-EMF, only the winding resistance."""
    pos(vm=vm, ohm=ohm)
    out = {"amp": vm / ohm}
    lines = ["%s at start and when the motor is blocked  (Ohm's law; back-EMF limits it only while turning)" % show(out["amp"], "A")]
    bad = []
    if limit is not None and out["amp"] > limit:
        bad.append("above the %s of the driver: it needs current regulation, or a larger driver [DRV8870 p10]" % show(limit, "A"))
    return out, lines, bad


def driver(amp, rds, theta=None, ta=25.0, tjmax=None):
    """Driver chip with MOSFETs inside. amp: RMS. rds: high side plus low side, hot."""
    pos(amp=amp, rds=rds)
    out = {"watt": amp ** 2 * rds}
    lines = ["heat %s, without switching loss  [DRV8870 p12, p16]" % show(out["watt"], "W"),
             "the current printed on page one of a datasheet is often a short peak  [DRV8870 p10; SLVA505 p2]"]
    bad = []
    junction(out["watt"], theta, ta, tjmax, out, lines, bad, "DRV8870 p16")
    return out, lines, bad


def trip(ohm, vref=None, gain=10.0, rms=None, watt=None, start=None):
    """Sense resistor: trip current, its heat and its signal. gain: from the driver's datasheet."""
    pos(ohm=ohm, gain=gain)
    if vref is None and rms is None:
        raise ValueError("give vref, rms, or both")
    out, lines, bad = {}, [], []
    if vref is not None:
        pos(vref=vref)
        out["trip"] = vref / (gain * ohm)
        lines.append("trips at %s  [DRV8870 p9]" % show(out["trip"], "A"))
        if start is not None and out["trip"] <= start:
            bad.append("below the start current of %s: the motor starts slowly or not at all [DRV8870 p10]" % show(start, "A"))
    if rms is not None:
        pos(rms=rms)
        out.update(watt=rms ** 2 * ohm, volt=rms * ohm)
        lines.append("the resistor takes %s and gives %s  [DRV8870 p12; SLVA959 p32]" % (show(out["watt"], "W"), show(out["volt"], "V")))
        if watt is not None and out["watt"] > watt:
            bad.append("more than its rating of %s: use several in parallel [DRV8870 p12]" % show(watt, "W"))
    return out, lines, bad


def gate(qgd, time, qg=None, khz=None, n=1.0, vdrv=None):
    """Gate current for a chosen switching time, and the average current of the gate supply."""
    pos(qgd=qgd, time=time, n=n)
    out = {"amp": qgd / time}
    lines = ["%s of gate current  [SLVAF66 p10; SLVA714 p6]" % show(out["amp"], "A"),
             "100 to 300 ns is a good first choice; faster rings more, slower heats more  [SLVAF66 p7, p10]"]
    if (qg is None) != (khz is None):
        raise ValueError("give both qg and khz, or neither")
    if qg is not None:
        pos(qg=qg, khz=khz)
        out["average"] = qg * n * khz * 1000
        lines.append("the gate supply gives %s on average for %d MOSFETs  [SLVA714 p7]" % (show(out["average"], "A"), n))
        if vdrv is not None:
            pos(vdrv=vdrv)
            out["watt"] = vdrv * out["average"]
            lines.append("that is %s, mostly in the driver chip  [SLUA618 p12-13]" % show(out["watt"], "W"))
    return out, lines, []


def fet(amp, rds, vds, on, off, khz, theta=None, ta=25.0, tjmax=None, duty=1.0):
    """Heat of one outside MOSFET with an inductive load. rds: at the hot temperature."""
    pos(amp=amp, rds=rds, vds=vds, on=on, off=off, khz=khz)
    if not 0 < duty <= 1:
        raise ValueError("duty is a fraction")
    out = {"conduction": amp ** 2 * rds * duty, "switching": vds * amp * (on + off) / 2 * khz * 1000}
    out["watt"] = out["conduction"] + out["switching"]
    lines = ["conduction %s, switching %s, together %s  [SLUA618 p13-14]" % tuple(show(out[k], "W") for k in ("conduction", "switching", "watt")),
             "the switching part is a rough estimate; the source says so itself  [SLUA618 p14]"]
    bad = []
    junction(out["watt"], theta, ta, tjmax, out, lines, bad, "DRV8870 p16")
    return out, lines, bad


def turnon(vth, cgd, slew, ohm=None, tj=100.0):
    """Can a fast switch node turn an off MOSFET on? ohm: driver pull-down, gate resistor and the gate's own."""
    pos(vth=vth, cgd=cgd, slew=slew)
    hot = vth - 0.007 * (tj - 25)
    if hot <= 0:
        raise ValueError("no threshold left at this temperature with this rule of thumb: use the datasheet's curve")
    out = {"vth_hot": hot, "ohm_max": hot / (cgd * slew * 1e6)}
    lines = ["the hot threshold is %s; the path from gate to source must stay below %s  [SLUA618 p22 eq 22]" % (show(hot, "V"), show(out["ohm_max"], "ohm")),
             "use the smallest threshold in the datasheet. Two on at once short the supply  [SLVA714 p15-17; SLVAF66 p7]",
             "measured on fast SiC and GaN bridges: stray gate inductance can even keep it oscillating  [LEMMON p1-2, p11]"]
    bad = ["%s is too much [SLUA618 p22]" % show(ohm, "ohm")] if ohm is not None and ohm > out["ohm_max"] else []
    return out, lines, bad


def bootstrap(qg, vdd, vf=0.6, ohm=None, cap=None, duty=0.5):
    """Bootstrap capacitor, its supply capacitor and resistor."""
    pos(qg=qg, vdd=vdd, vf=vf)
    if vf >= vdd:
        raise ValueError("vf must be below vdd")
    if not 0 < duty < 1:
        raise ValueError("at 100 % duty the capacitor is never refilled: use a charge pump")
    need = 10 * qg / (vdd - vf)
    use = need if cap is None else cap
    pos(cap=use)
    out = {"boot": need, "supply": 10 * use}
    lines = ["bootstrap capacitor at least %s, still there at its working voltage  [SLUA887 p3]" % show(need, "F"),
             "supply capacitor at least %s; rate both for twice vdd  [SLUA887 p4]" % show(out["supply"], "F")]
    bad = ["%s is too small [SLUA887 p3]" % show(cap, "F")] if cap is not None and cap < need else []
    if ohm is not None:
        pos(ohm=ohm)
        out.update(peak=(vdd - vf) / ohm, joule=use * (vdd - vf) ** 2 / 2, tau=ohm * use / duty)
        lines.append("first charge %s peak: diode and resistor must survive it; time constant %s  [SLUA887 p6]" % (show(out["peak"], "A"), show(out["tau"], "s")))
    return out, lines, bad


def snubber(mhz, pf, v=None, khz=None):
    """RC snubber from the measured ringing. pf: output capacitance of the MOSFET at the supply voltage."""
    pos(mhz=mhz, pf=pf)
    cp, w = pf * 1e-12, 2 * math.pi * mhz * 1e6
    out = {"henry": 1 / (w * w * cp), "ohm": 1 / (2 * w * cp), "cap_min": cp / 2, "cap_max": 2 * cp}
    lines = ["stray inductance %s; start with %s and %s to %s  [SLPA010 p12]" % (show(out["henry"], "H"), show(out["ohm"], "ohm"), show(cp / 2, "F"), show(2 * cp, "F")),
             "first shorten the loop: better placement alone took 25 V down to 20 V in TI's test  [SLPA010 p8]",
             "measure at the MOSFET with a short ground spring, not the long clip  [SLPA010 p4]"]
    if (v is None) != (khz is None):
        raise ValueError("give both v and khz, or neither")
    if v is not None:
        pos(v=v, khz=khz)
        out["watt"] = 2 * (2 * cp) * v * v / 2 * khz * 1000
        lines.append("the resistor takes up to %s, charging and discharging  (C V^2 f; the source counts one of the two) [SLPA010 p12]" % show(out["watt"], "W"))
    return out, lines, []


def pump(cap, vm, amp=None, l=None, joule=None, max=None):
    """Supply voltage after a motor or coil gives its energy back, when the supply cannot take it."""
    pos(cap=cap, vm=vm)
    if (l is None) == (joule is None):
        raise ValueError("give either l with amp, or joule")
    if joule is None:
        pos(l=l, amp=amp or 0)
        joule = l * amp ** 2 / 2
    pos(joule=joule)
    out = {"joule": joule, "volt": math.sqrt(vm * vm + 2 * joule / cap)}
    lines = ["%s comes back; the supply rises to %.1f V  (energy balance, nothing lost)" % (show(out["joule"], "J"), out["volt"]),
             "a turning mass gives back much more: add J w^2 / 2 with --joule",
             "the capacitors are the store for it  [SLVAF66 p11; DRV8870 p14]"]
    bad = ["above the %.1f V given as the limit: more capacitance, or a clamp" % max] if max is not None and out["volt"] > max else []
    return out, lines, bad


COMMANDS = {
    "stall": (stall, "vm ohm", "limit"),
    "driver": (driver, "amp rds", "theta ta=25 tjmax"),
    "trip": (trip, "ohm", "vref gain=10 rms watt start"),
    "gate": (gate, "qgd time", "qg khz n=1 vdrv"),
    "fet": (fet, "amp rds vds on off khz", "theta ta=25 tjmax duty=1"),
    "turnon": (turnon, "vth cgd slew", "ohm tj=100"),
    "bootstrap": (bootstrap, "qg vdd", "vf=0.6 ohm cap duty=0.5"),
    "snubber": (snubber, "mhz pf", "v khz"),
    "pump": (pump, "cap vm", "amp l joule max"),
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="what", required=True)
    for name, (fn, need, extra) in COMMANDS.items():
        p = sub.add_parser(name, help=fn.__doc__.strip().splitlines()[0].replace("%", "%%"), description=fn.__doc__)
        p.add_argument("--json", action="store_true")
        for word in need.split() + extra.split():
            key, _, default = word.partition("=")
            kind = number
            if key[0] == "@":                   # a word, not a number
                key, kind = key[1:], str
            many = key[0] == "*"                # may be given more than once
            key = key.lstrip("*")
            p.add_argument("--" + key, type=str if many else kind, required=word in need.split(),
                           action="append" if many else "store", default=default or None)
    # before Python 3.14 argparse takes the -3:3 in "--stage -3:3" for an option
    words = []
    for w in sys.argv[1:] if argv is None else argv:
        if words and re.match(r"--[a-z]\w*$", words[-1]) and re.match(r"-[.\d]", w):
            words[-1] += "=" + w
        else:
            words.append(w)
    a = vars(ap.parse_args(words))
    fn, as_json = COMMANDS[a.pop("what")][0], a.pop("json")
    try:
        out, lines, bad = fn(**a)
    except ValueError as e:
        print("error: %s" % e, file=sys.stderr)
        return 2
    if as_json:
        print(json.dumps(dict(out, problems=bad)))
    else:
        print("\n".join(lines + ["! " + b for b in bad]))
        text = "\n".join(lines + bad)
        print("\n".join("  %s: %s" % (k, SOURCES[k]) for k in sorted(SOURCES) if re.search(r"\b%s\b" % k, text)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
