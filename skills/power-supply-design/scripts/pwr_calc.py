#!/usr/bin/env python3
"""Power supply numbers. Every result names the source of its formula or limit.

    python pwr_calc.py buck    --vin 12 --vout 3.3 --iout 2 --fs 500k --ilim 3.5   # coil, peak current, ripple
    python pwr_calc.py boost   --vin 3 --vout 5 --iout 0.5 --fs 1M --ilim 2        # use the LOWEST input voltage
    python pwr_calc.py invert  --vin 12 --vout 3.3 --fs 2.5M --l 2.2u --ilim 1.3   # negative rail; vout as a positive number
    python pwr_calc.py ldo     --vin 5 --vout 3.3 --iout 0.3 --theta 60 --tjmax 125
    python pwr_calc.py divider --vout 3.3 --vref 0.8 --ifb 100n                    # feedback resistors
    python pwr_calc.py cin     --vin 12 --vout 1.2 --iout 6 --fs 600k --dv 0.24    # input capacitor
    python pwr_calc.py bulk    --step 2.774 --l 560n --dv 0.1                      # for a sudden load
    python pwr_calc.py emi     --att 40 --fs 800k --cin 20u --l 1u                 # LC filter in front
    python pwr_calc.py stable  --vin 9 --watt 10 --l 4.7u --c 10u --r 0.05         # does that filter oscillate?
    python pwr_calc.py hotplug --vin 12 --l 1u --c 10u --r 0.1 --max 18            # plugging in a live cable

Values take p, n, u, m, k and M. --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced or given limit is broken, 2 = the input makes no sense.
Pages and links: references/power-method.md. Estimates, not a simulation.
"""
import argparse
import json
import math
import re
import sys

SOURCES = {
    "SLVA477": "TI SLVA477C, Basic Calculation of a Buck Converter's Power Stage",
    "SLVA372": "TI SLVA372D, Basic Calculation of a Boost Converter's Power Stage",
    "SLVAFC5": "TI SLVAFC5, TPS629210-Q1 in an Inverting Buck-Boost Topology",
    "SLVA118": "TI SLVA118A, Digital Designer's Guide to Linear Voltage Regulators",
    "SLYT670": "M. Xie, How to select input capacitors for a buck converter, AAJ 2Q 2016",
    "SLTA055": "TI SLTA055, Input and Output Capacitor Selection",
    "SNVA489": "TI SNVA489C (AN-2162), Simple Success With Conducted EMI",
    "SNVA801": "TI SNVA801, Analysis and Design of Input Filter for DC-DC Circuit",
    "AZZANO": "Azzano et al., Energies 12, 4048, 2019 (journal)",
    "ALDHAHERI": "Aldhaheri and Etemadi, Energies 10, 470, 2017 (journal)",
    "SLUAAL8": "TI SLUAAL8, How to Solve Voltage Overshoot While Hot Plugging",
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


def eff_ok(eff):
    if not 0 < eff <= 1:
        raise ValueError("eff is a fraction, for example 0.9")


def buck(vin, vout, iout, fs, eff=0.9, l=None, cout=None, esr=0.0, ilim=None, dv=None, step=None, over=None):
    """Step-down: duty cycle, coil, peak current, output ripple. Use the highest input voltage."""
    pos(vin=vin, vout=vout, iout=iout, fs=fs)
    eff_ok(eff)
    if vout >= vin * eff:
        raise ValueError("a buck converter needs an input above vout / eff")
    duty = vout / (vin * eff)
    coil = lambda part: vout * (vin - vout) / (part * iout * fs * vin)
    out = {"duty": duty, "l_min": coil(0.4), "l_max": coil(0.2)}
    lines = ["duty cycle %.1f %%  [SLVA477 p2]" % (duty * 100),
             "coil %s to %s for 40 to 20 %% ripple; a datasheet value wins  [SLVA477 p3]" % (show(out["l_min"], "H"), show(out["l_max"], "H"))]
    bad = []
    if l is None:
        l = coil(0.3)
        lines.append("no coil given: %s (30 %% ripple) assumed below" % show(l, "H"))
    pos(l=l)
    ripple = (vin - vout) * duty / (fs * l)
    out.update(l=l, ripple=ripple, peak=iout + ripple / 2)
    lines.append("coil ripple %s, peak %s: the coil must not saturate there  [SLVA477 p2-3]" % (show(ripple, "A"), show(out["peak"], "A")))
    if ripple / 2 > iout:
        lines.append("the ripple is more than twice the load: these formulas assume a coil current that never reaches zero")
    if ilim is not None:
        pos(ilim=ilim)
        out["iout_max"] = ilim - ripple / 2
        lines.append("the chip can deliver %s; ilim must be the datasheet's minimum  [SLVA477 p3]" % show(out["iout_max"], "A"))
        if out["iout_max"] < iout:
            bad.append("less than the %s that is needed [SLVA477 p3]" % show(iout, "A"))
    if cout is not None:
        pos(cout=cout)
        if esr < 0:
            raise ValueError("esr cannot be negative")
        out["ripple_v"] = ripple / (8 * fs * cout) + esr * ripple
        lines.append("output ripple at most %s, capacitor and ESR added  [SLVA477 p5]" % show(out["ripple_v"], "V"))
        if dv is not None and out["ripple_v"] > dv:
            bad.append("more ripple than the %s given as the limit" % show(dv, "V"))
        if step is not None:
            pos(step=step)
            out["overshoot"] = step ** 2 * l / (2 * vout * cout)
            lines.append("overshoot %s when %s of load disappears  [SLVA477 p5]" % (show(out["overshoot"], "V"), show(step, "A")))
            if over is not None and out["overshoot"] > over:
                bad.append("more overshoot than the %s given as the limit" % show(over, "V"))
    elif dv is not None:
        pos(dv=dv)
        out["cout_min"] = ripple / (8 * fs * dv)
        lines.append("output capacitor at least %s, at its working voltage, without ESR  [SLVA477 p5]" % show(out["cout_min"], "F"))
    return out, lines, bad


def boost(vin, vout, iout, fs, eff=0.8, l=None, cout=None, esr=0.0, ilim=None, dv=None):
    """Step-up: duty cycle, coil, switch current, output ripple. Use the lowest input voltage."""
    pos(vin=vin, vout=vout, iout=iout, fs=fs)
    eff_ok(eff)
    if vout <= vin:
        raise ValueError("a boost converter needs an output above its input")
    duty = 1 - vin * eff / vout
    coil = lambda part: vin * (vout - vin) / (part * iout * vout / vin * fs * vout)
    out = {"duty": duty, "l_min": coil(0.4), "l_max": coil(0.2)}
    lines = ["duty cycle %.1f %%  [SLVA372 p2]" % (duty * 100),
             "coil %s to %s for 40 to 20 %% ripple; a datasheet value wins  [SLVA372 p4]" % (show(out["l_min"], "H"), show(out["l_max"], "H"))]
    bad = []
    if l is None:
        l = coil(0.3)
        lines.append("no coil given: %s (30 %% ripple) assumed below" % show(l, "H"))
    pos(l=l)
    ripple = vin * duty / (fs * l)
    out.update(l=l, ripple=ripple, peak=ripple / 2 + iout / (1 - duty))
    lines.append("switch and coil peak %s, for only %s of load  [SLVA372 p3]" % (show(out["peak"], "A"), show(iout, "A")))
    if ilim is not None:
        pos(ilim=ilim)
        out["iout_max"] = (ilim - ripple / 2) * (1 - duty)
        lines.append("the chip can deliver %s; ilim must be the datasheet's minimum  [SLVA372 p3]" % show(max(out["iout_max"], 0), "A"))
        if out["iout_max"] < iout:
            bad.append("less than the %s that is needed [SLVA372 p3]" % show(iout, "A"))
    if cout is not None:
        pos(cout=cout)
        if esr < 0:
            raise ValueError("esr cannot be negative")
        out["ripple_v"] = iout * duty / (fs * cout) + esr * (iout / (1 - duty) + ripple / 2)
        lines.append("output ripple at most %s, capacitor and ESR added  [SLVA372 p6]" % show(out["ripple_v"], "V"))
        if dv is not None and out["ripple_v"] > dv:
            bad.append("more ripple than the %s given as the limit" % show(dv, "V"))
    elif dv is not None:
        pos(dv=dv)
        out["cout_min"] = iout * duty / (fs * dv)
        lines.append("output capacitor at least %s, at its working voltage, without ESR  [SLVA372 p6]" % show(out["cout_min"], "F"))
    return out, lines, bad


def invert(vin, vout, fs, l, ilim, eff=0.85, iout=None):
    """Negative rail from a buck chip. vout is the size of the negative voltage."""
    pos(vin=vin, vout=vout, fs=fs, l=l, ilim=ilim)
    eff_ok(eff)
    duty = vout / (vout + vin) / eff
    if duty >= 1:
        raise ValueError("no duty cycle below 100 % reaches this voltage")
    ripple = vin * duty / (fs * l)
    out = {"duty": duty, "ripple": ripple, "iout_max": (ilim - ripple / 2) * (1 - duty), "chip_volt": vin + vout}
    lines = ["duty cycle %.1f %%, coil ripple %s  [SLVAFC5 p5]" % (duty * 100, show(ripple, "A")),
             "the chip can deliver %s, less than as a buck  [SLVAFC5 p5]" % show(max(out["iout_max"], 0), "A"),
             "the chip sees %s between its supply and its ground pin: compare with its maximum" % show(out["chip_volt"], "V")]
    bad = ["less than the %s that is needed [SLVAFC5 p5]" % show(iout, "A")] if iout is not None and out["iout_max"] < iout else []
    return out, lines, bad


def ldo(vin, vout, iout, theta=None, ta=25.0, tjmax=None, dropout=None):
    """Linear regulator: heat, junction temperature, headroom."""
    pos(vin=vin, vout=vout, iout=iout)
    if vout >= vin:
        raise ValueError("a linear regulator needs an input above its output")
    out = {"watt": (vin - vout) * iout, "eff": vout / vin}
    out["watt_worst"] = (vin * 1.05 - vout * 0.98) * iout
    lines = ["heat %s; with the input 5 %% high and the output 2 %% low %s  [SLVA118 p3, p18]" % (show(out["watt"], "W"), show(out["watt_worst"], "W")),
             "efficiency %.0f %% at best  [SLVA118 p14]" % (out["eff"] * 100)]
    bad = []
    if theta is not None:
        pos(theta=theta)
        out["tj"] = ta + out["watt_worst"] * theta
        lines.append("junction %.0f C at %.0f C around it, if the board matches the one behind theta  [SLVA118 p5]" % (out["tj"], ta))
        if tjmax is not None and out["tj"] > tjmax:
            bad.append("above the %.0f C given as the limit [SLVA118 p5]" % tjmax)
    if dropout is not None:
        pos(dropout=dropout)
        out["headroom"] = vin - vout - dropout
        lines.append("headroom %.2f V above the dropout voltage  [SLVA118 p16]" % out["headroom"])
        if out["headroom"] < 0:
            bad.append("the regulator leaves regulation: the input is too low [SLVA118 p16]")
    return out, lines, bad


def divider(vout, vref, ifb, r2=None):
    """Feedback resistors: r1 from output to pin, r2 from pin to ground."""
    pos(vout=vout, vref=vref, ifb=ifb)
    if vout <= vref:
        raise ValueError("vout must be above vref")
    limit = vref / (100 * ifb)
    r2 = limit if r2 is None else r2
    pos(r2=r2)
    out = {"r2_max": limit, "r2": r2, "r1": r2 * (vout / vref - 1), "amp": vref / r2}
    lines = ["r2 at most %s, so that the pin current changes the voltage by less than 1 %%  [SLVA477 p4]" % show(limit, "ohm"),
             "r1 %s with r2 %s; the pair takes %s all the time  [SLVA477 p5]" % (show(out["r1"], "ohm"), show(r2, "ohm"), show(out["amp"], "A"))]
    bad = ["r2 is too large: the pin current disturbs the output voltage [SLVA477 p4]"] if r2 > limit * 1.001 else []
    return out, lines, bad


def cin(vin, vout, iout, fs, dv=75e-3, eff=0.9, l=None, cap=None):
    """Ceramic input capacitor of a buck converter. Run it at both ends of the input range."""
    pos(vin=vin, vout=vout, iout=iout, fs=fs, dv=dv)
    eff_ok(eff)
    duty = vout / (vin * eff)
    if duty >= 1:
        raise ValueError("a buck converter needs an input above vout / eff")
    ripple = 0.0
    if l is not None:
        pos(l=l)
        ripple = (1 - duty) * vout / (l * fs * iout)
    out = {"duty": duty, "farad": duty * (1 - duty) * iout / (dv * fs),
           "rms": iout * math.sqrt(duty * ((1 - duty) + ripple ** 2 / 12))}
    lines = ["at least %s that is still there at %.3g V  [SLYT670 p2]" % (show(out["farad"], "F"), vin),
             "it carries %s RMS: check its heating curve  [SLYT670 p2-3]" % show(out["rms"], "A"),
             "ripple allowed here %s; TI asks for less than 75 mV on its modules  [SLTA055 p2]" % show(dv, "V")]
    bad = []
    if cap is not None:
        pos(cap=cap)
        if cap < out["farad"]:
            bad.append("%s is too small [SLYT670 p2]" % show(cap, "F"))
    return out, lines, bad


def bulk(step, l, dv, vin=None, vout=None, eff=0.9):
    """Bulk capacitor for a sudden load. With vin and vout, step is the output step."""
    pos(step=step, l=l, dv=dv)
    if (vin is None) != (vout is None):
        raise ValueError("give both vin and vout, or neither")
    if vin is not None:
        pos(vin=vin, vout=vout)
        eff_ok(eff)
        step = step * vout / (vin * eff)
    out = {"input_step": step, "farad": 1.21 * step ** 2 * l / dv ** 2}
    return out, ["input step %s, needs %s of bulk capacitance  [SLTA055 p5-6]" % (show(step, "A"), show(out["farad"], "F")),
                 "l is the coil or cable in front; without a filter coil TI uses 50 nH  [SLTA055 p6]"], []


def emi(fs, cin, l, att=None, ripple=None, limit=None):
    """LC filter in front of a converter. Give att in dB, or ripple in V with the limit in dBuV."""
    pos(fs=fs, cin=cin, l=l)
    if att is None:
        if ripple is None or limit is None:
            raise ValueError("give att, or both ripple and limit")
        pos(ripple=ripple)
        att = 20 * math.log10(ripple / 1e-6) - limit
    pos(att=att)
    k = cin * l * (2 * math.pi * fs / 10) ** 2 - 1
    cfb = (10 ** (att / 40) / (2 * math.pi * fs)) ** 2 / l
    out = {"att_db": att, "cfb": cfb, "cd": 4 * cin, "esr_d": math.sqrt(l / cin)}
    if k <= 0:
        return out, ["needs %.0f dB" % att], ["the resonance cannot get a decade below the switching frequency: take a larger coil or input capacitor [SNVA489 p6]"]
    out["cfa"] = cin / k
    out["cf"] = max(out["cfa"], cfb)
    return out, ["needs %.0f dB; filter capacitor at least %s  [SNVA489 p5-6]" % (att, show(out["cf"], "F")),
                 "damping: %s or more with about %s of series resistance  [SNVA489 p6]" % (show(out["cd"], "F"), show(out["esr_d"], "ohm")),
                 "then run 'stable'. Differential noise only; noise through stray capacitance needs other parts"], []


def stable(vin, watt, l, c, r):
    """Can the input filter oscillate? Use the lowest input voltage and the full input power."""
    pos(vin=vin, watt=watt, l=l, c=c, r=r)
    rin = vin ** 2 / watt
    need = max(l / (c * rin), 0)
    out = {"r_in": rin, "r_min": need, "r_max": rin,
           "damping": (rin * c * r - l) / (2 * math.sqrt(l * c * rin * (rin - r))) if r < rin else float("nan")}
    lines = ["the converter looks like -%s  [SNVA801 p9; AZZANO p2]" % show(rin, "ohm"),
             "the series resistance must lie between %s and that value  [SNVA801 p10; AZZANO p8]" % show(need, "ohm"),
             "the same rule in other words: the filter's peak impedance must stay below the converter's  [ALDHAHERI section 1]"]
    bad = []
    if r >= rin:
        bad.append("the source resistance is too high for this power [SNVA801 p10]")
        out["damping"] = None
    else:
        lines.append("damping ratio %.2g; a small value still rings  [SNVA801 p10]" % out["damping"])
        if r <= need:
            bad.append("the filter oscillates: add a damping capacitor of 4 times C with a series resistor [SNVA801 p10; AZZANO p8]")
    return out, lines, bad


def hotplug(vin, l, c, r, max=None):
    """Peak voltage when a live cable is plugged in. l and r: cable plus capacitor resistance."""
    pos(vin=vin, l=l, c=c, r=r)
    need = 2 * math.sqrt(l / c)
    z = r / need
    peak = vin if z >= 1 else vin * (1 + math.exp(-math.pi * z / math.sqrt(1 - z * z)))
    out = {"r_no_ring": need, "peak": peak}
    lines = ["peak %s  [SLUAAL8 p2 eq 3]" % show(peak, "V"), "no ringing from %s in series  [SLUAAL8 p4]" % show(need, "ohm"),
             "ceramic capacitors lose capacitance as the voltage rises, so the real peak can be higher"]
    bad = []
    if max is not None and peak > max:
        bad.append("above the %s given as the limit: add an RC snubber or a TVS diode [SLUAAL8 p4-5]" % show(max, "V"))
    return out, lines, bad


COMMANDS = {
    "buck": (buck, "vin vout iout fs", "eff=0.9 l cout esr=0 ilim dv step over"),
    "boost": (boost, "vin vout iout fs", "eff=0.8 l cout esr=0 ilim dv"),
    "invert": (invert, "vin vout fs l ilim", "eff=0.85 iout"),
    "ldo": (ldo, "vin vout iout", "theta ta=25 tjmax dropout"),
    "divider": (divider, "vout vref ifb", "r2"),
    "cin": (cin, "vin vout iout fs", "dv=75m eff=0.9 l cap"),
    "bulk": (bulk, "step l dv", "vin vout eff=0.9"),
    "emi": (emi, "fs cin l", "att ripple limit"),
    "stable": (stable, "vin watt l c r", ""),
    "hotplug": (hotplug, "vin l c r", "max"),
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
