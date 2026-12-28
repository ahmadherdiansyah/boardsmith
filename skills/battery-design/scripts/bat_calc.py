#!/usr/bin/env python3
"""Lithium-ion battery numbers. Every result names the source of its formula or limit.

    python bat_calc.py charge  --mah 1000 --ma 500 --temp 25                       # rate, precharge, end current, cold and heat
    python bat_calc.py runtime --mah 1000 --load 250m:2 --load 50u:58 --use 0.8    # amps:seconds, repeated for ever
    python bat_calc.py idle    --mah 1000 --ua 40                                  # days until the leaks empty it
    python bat_calc.py sag     --v 3.6 --ohm 0.15 --amp 2 --vmin 3.3               # voltage under a pulse
    python bat_calc.py heat    --vin 5.25 --vbat 2.85 --ma 1000 --theta 50 --tjmax 125   # linear charger
    python bat_calc.py protect --over 4.3 --under 2.4 --vcharge 4.2 --cutoff 3.0   # protection chip against charger and load

For cells with a graphite anode and a 4.2 V charge voltage unless you say otherwise.
Values take p, n, u, m, k and M. --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced or given limit is broken, 2 = the input makes no sense.
Pages and links: references/battery-method.md. The cell's own datasheet wins over all of this.
"""
import argparse
import json
import math
import re
import sys

SOURCES = {
    "AN947": "Microchip AN947, Charging Lithium-Ion/Lithium-Polymer Batteries, 2004",
    "AN1149": "Microchip AN1149, Li-Ion Battery Charger and Load Sharing System",
    "SLYT365": "TI SLYT365, Li-ion battery-charger solutions for JEITA compliance, 2010",
    "MENDOZA": "Mendoza-Hernandez et al., Electrochemistry 88(3), 2020 (journal)",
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


def charge(mah, ma, temp=25.0, volt=4.2, rated=4.2):
    """Is this charge current safe at this cell temperature? rated: the cell's charge voltage."""
    pos(mah=mah, ma=ma, volt=volt, rated=rated)
    rate = ma / mah
    out = {"c_rate": rate, "precharge_ma": 0.1 * mah, "end_ma": [0.07 * mah, 0.1 * mah]}
    lines = ["%.2f C; not above 1 C unless the cell's datasheet allows it  [AN1149 p7]" % rate,
             "below about 2.8 V precharge with at most %.0f mA, with a timer  [AN947 p4]" % out["precharge_ma"],
             "stop at %.0f to %.0f mA, with a safety timer beside it  [AN947 p7]" % tuple(out["end_ma"])]
    bad = []
    if rate > 1:
        bad.append("more than 1 C [AN1149 p7]")
    if volt > rated * 1.0001:
        bad.append("the charge voltage is above what the cell is rated for [AN947 p4]")
    elif volt < rated * 0.99:
        lines.append("1 % below the rated voltage already costs 8 to 9 % of the capacity  [AN947 p6]")
    if temp < 0 or temp > 60:
        bad.append("no charging at %.0f C [SLYT365 p2-4]" % temp)
    elif temp < 10:
        lines.append("between 0 and 10 C at most half the normal current  [SLYT365 p3]")
        if rate > 0.5:
            bad.append("too much current for a cold cell: lithium can plate [SLYT365 p2-3; MENDOZA p1-3]")
    elif temp > 45:
        lines.append("between 45 and 60 C at most 4.06 V; many cells stop at 45 C  [SLYT365 p4; AN947 p7]")
        if volt > 4.06 * rated / 4.2:
            bad.append("too much voltage for a hot cell [SLYT365 p4]")
    return out, lines, bad


def runtime(mah, load, use=0.8, need=None):
    """Hours from a repeating load. use: the share of the capacity that you can really take."""
    pos(mah=mah)
    if not 0 < use <= 1:
        raise ValueError("use is a fraction, for example 0.8")
    charge_, time, peak = 0.0, 0.0, 0.0
    for item in load or []:
        try:
            amp, sec = (number(x) for x in item.split(":"))
        except (ValueError, argparse.ArgumentTypeError):
            raise ValueError("a load is written amps:seconds, for example 250m:2")
        if amp < 0:
            raise ValueError("a load current cannot be negative")
        pos(seconds=sec)
        charge_, time, peak = charge_ + amp * sec, time + sec, max(peak, amp)
    pos(charge=charge_)
    avg = charge_ / time
    out = {"average_a": avg, "peak_a": peak, "hours": mah / 1000 * use / avg}
    lines = ["average %s, peak %s" % (show(avg, "A"), show(peak, "A")),
             "about %.4g hours = %.3g days with %.0f %% of the capacity  (charge divided by current)" % (out["hours"], out["hours"] / 24, use * 100),
             "in a test a new 950 mAh cell gave 105 minutes at 500 mA, 92 % of its rating; cold, age and pulses take more  [AN1149 p6-7]"]
    bad = ["shorter than the %.4g hours that are needed" % need] if need is not None and out["hours"] < need else []
    return out, lines, bad


def idle(mah, ua, need=None):
    """Days until what stays connected has emptied the battery: divider, protection, sleeping chips."""
    pos(mah=mah, ua=ua)
    out = {"days": mah * 1000 / ua / 24}
    lines = ["%.4g days, before the cell's own self-discharge  (charge divided by current)" % out["days"],
             "a charger without input should take a few uA at most, better below 1 uA  [AN947 p7]"]
    return out, lines, ["shorter than the %.4g days that are needed" % need] if need is not None and out["days"] < need else []


def sag(v, ohm, amp, vmin=None):
    """Voltage under load: cell, protection MOSFETs, connector and tracks in ohm."""
    pos(v=v, ohm=ohm, amp=amp)
    out = {"volt": v - amp * ohm}
    lines = ["%.2f V while %s flows  (Ohm's law)" % (out["volt"], show(amp, "A")),
             "use the resistance of an old, cold cell, near the end of its charge"]
    bad = []
    if vmin is not None and out["volt"] < vmin:
        bad.append("below the %.2f V that the circuit needs: it can reset with charge left" % vmin)
    return out, lines, bad


def heat(vin, vbat, ma, theta=None, ta=25.0, tjmax=None):
    """Heat in a linear charger. Worst: highest input, cell just above the precharge limit."""
    pos(vin=vin, vbat=vbat, ma=ma)
    if vbat >= vin:
        raise ValueError("a linear charger needs an input above the battery")
    out = {"watt": (vin - vbat) * ma / 1000}
    lines = ["%s in the charger  [AN947 p11]" % show(out["watt"], "W")]
    bad = []
    if theta is not None:
        pos(theta=theta)
        out["tj"] = ta + out["watt"] * theta
        lines.append("junction %.0f C; many chargers cut the current first, so charging takes longer  [AN1149 p7]" % out["tj"])
        if tjmax is not None and out["tj"] > tjmax:
            bad.append("above the %.0f C given as the limit" % tjmax)
    return out, lines, bad


def protect(over, under, vcharge=4.2, cutoff=None):
    """Do the protection chip's levels fit the charger and the load? It is the last line, not the normal stop."""
    pos(over=over, under=under, vcharge=vcharge)
    if under >= over:
        raise ValueError("under must be below over")
    out = {"above_charger": over - vcharge}
    lines = ["opens at %.2f V and %.2f V; typical 4.3 to 4.35 V and 2.0 to 2.5 V  [AN947 p4]" % (over, under)]
    bad = []
    if over <= vcharge:
        bad.append("the protection opens before the charger finishes")
    if over > 4.35 * vcharge / 4.2 + 1e-9:
        bad.append("the protection opens too late for this cell [AN947 p4]")
    if under < 2.0:
        bad.append("below 2 V the copper starts to dissolve: permanent damage [AN947 p4]")
    if cutoff is not None:
        pos(cutoff=cutoff)
        out["below_cutoff"] = cutoff - under
        if cutoff <= under:
            bad.append("the circuit never stops by itself: the protection cuts it off without warning")
        if cutoff < 2.8:
            bad.append("the circuit runs below the 2.8 V end voltage [AN947 p4]")
    else:
        bad.append("no cutoff given: something must stop the load at about 2.8 V or above [AN947 p4]")
    return out, lines, bad


COMMANDS = {
    "charge": (charge, "mah ma", "temp=25 volt=4.2 rated=4.2"),
    "runtime": (runtime, "mah *load", "use=0.8 need"),
    "idle": (idle, "mah ua", "need"),
    "sag": (sag, "v ohm amp", "vmin"),
    "heat": (heat, "vin vbat ma", "theta ta=25 tjmax"),
    "protect": (protect, "over under", "vcharge=4.2 cutoff"),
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
