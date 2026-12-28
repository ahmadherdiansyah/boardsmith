#!/usr/bin/env python3
"""Radio numbers. Every result names the source of its formula or limit.

    python rf_calc.py link     --mhz 868 --m 500 --tx 14 --sens -110 --gt 2 --gr 2   # does it reach?
    python rf_calc.py ground   --mhz 868 --m 2000 --ht 2 --hr 1.5                    # loss close to the ground
    python rf_calc.py field    --mhz 1736 --eirp -45 --limit 54                      # field at 3 m, in dBuV/m
    python rf_calc.py noise    --stage 20:2 --stage -3:3 --bw 2M --snr 10            # gain:noise figure, in dB
    python rf_calc.py intercept --stage 20:30 --stage 20:40                          # gain:output IP3
    python rf_calc.py filter   --n 5 --mhz 1300 --ripple 0.1 --at 2180               # low-pass values
    python rf_calc.py match    --rs 50 --rl 200 --mhz 1090                           # L network
    python rf_calc.py mismatch --vswr 2                                              # or --rl 9.5, or --ohm 75
    python rf_calc.py antenna  --mhz 868 --mm 40                                     # lengths, short whip

Values take p, n, u, m, k and M. --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced or given limit is broken, 2 = the input makes no sense.
Pages and links: references/rf-method.md. Estimates, not a simulation and not a measurement.
"""
import argparse
import json
import math
import re
import sys

SOURCES = {
    "P525": "ITU-R P.525-5, Calculation of free-space attenuation, 2024",
    "SWRA479": "TI SWRA479A, Achieving Optimum Radio Range",
    "SWRA046": "TI SWRA046A, ISM-Band and Short Range Device Antennas",
    "SWRA161": "TI SWRA161B (AN058), Antenna Selection Guide",
    "STEER2": "M. Steer, Microwave and RF Design IV: Modules, ch. 2.7 (open textbook)",
    "STEER4": "M. Steer, Microwave and RF Design IV: Modules, ch. 4.3 (open textbook)",
    "STEER7": "M. Steer, Microwave and RF Design IV: Modules, ch. 7.2 (open textbook)",
    "STEER64": "M. Steer, Microwave and RF Design III: Networks, ch. 6.4 (open textbook)",
}
C = 299792458.0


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


def db(x):
    return 10 * math.log10(x)


def lin(x):
    return 10 ** (x / 10)


def judge_link(rx, sens, lines, bad):
    margin = rx - sens
    lines.append("margin %.1f dB; 10 to 20 dB is usual, fading alone can take 15 dB  [SWRA479 p10]" % margin)
    if margin < 0:
        bad.append("the signal is below the receiver's sensitivity")
    elif margin < 10:
        bad.append("less than 10 dB of margin [SWRA479 p10]")
    return margin


def link(mhz, m, tx=None, sens=None, gt=0.0, gr=0.0, loss=0.0):
    """Free-space loss and the link budget. Real links lose more; see 'ground'."""
    pos(mhz=mhz, m=m)
    fsl = 20 * math.log10(4 * math.pi * m * mhz * 1e6 / C)
    out, lines, bad = {"loss_db": fsl}, ["free-space loss %.1f dB  [P525 p5]" % fsl], []
    if tx is not None:
        out["rx_dbm"] = tx + gt + gr - loss - fsl
        lines.append("received %.1f dBm  [SWRA479 p4]" % out["rx_dbm"])
        if sens is not None:
            out["margin_db"] = judge_link(out["rx_dbm"], sens, lines, bad)
    return out, lines, bad


def ground(mhz, m, ht, hr, tx=None, sens=None, gt=0.0, gr=0.0):
    """Loss over flat ground: a direct wave plus one reflection of the opposite sign."""
    pos(mhz=mhz, m=m, ht=ht, hr=hr)
    k = 2 * math.pi * mhz * 1e6 / C
    d1, d2 = math.hypot(m, ht - hr), math.hypot(m, ht + hr)
    re_ = math.cos(k * d1) / d1 - math.cos(k * d2) / d2
    im_ = math.sin(k * d1) / d1 - math.sin(k * d2) / d2
    size = math.hypot(re_, im_)
    if size == 0:
        raise ValueError("the two waves cancel completely here: move an antenna")
    out = {"loss_db": -20 * math.log10(size / (2 * k)), "free_db": 20 * math.log10(2 * k * d1)}
    lines = ["loss %.1f dB, against %.1f dB in free space  [SWRA479 p5]" % (out["loss_db"], out["free_db"]),
             "assumes flat ground, a grazing angle and total reflection; buildings add loss"]
    bad = []
    if tx is not None:
        out["rx_dbm"] = tx + gt + gr - out["loss_db"]
        lines.append("received %.1f dBm" % out["rx_dbm"])
        if sens is not None:
            out["margin_db"] = judge_link(out["rx_dbm"], sens, lines, bad)
    return out, lines, bad


def field(eirp, mhz=None, m=3.0, limit=None):
    """Field strength from radiated power (EIRP in dBm), to compare with an emission limit."""
    pos(m=m)
    e = eirp - 30 - 20 * math.log10(m / 1000) + 74.8
    out = {"dbuv_m": e, "uv_m": 10 ** (e / 20)}
    lines = ["%.1f dBuV/m = %.3g uV/m at %.3g m, in free space  [P525 p6 eq 8]" % (e, out["uv_m"], m)]
    if mhz is not None:
        pos(mhz=mhz)
        if m < C / (mhz * 1e6) / (2 * math.pi):
            raise ValueError("this close to the antenna the far-field formula does not hold")
    bad = ["above the %.1f dBuV/m given as the limit" % limit] if limit is not None and e > limit else []
    return out, lines, bad


def stages(items, names):
    if not items:
        raise ValueError("give at least one --stage")
    rows = []
    for item in items:
        try:
            row = [float(x) for x in item.split(":")]
        except ValueError:
            row = []
        if len(row) != 2 or not all(map(math.isfinite, row)):
            raise ValueError("a stage is written %s, both in dB" % names)
        rows.append(row)
    return rows


def noise(stage, bw=None, snr=None, need=None):
    """Noise figure of a chain, first stage first. A passive part: minus its loss, and its loss."""
    total, gain = 0.0, 1.0
    for i, (g, nf) in enumerate(stages(stage, "gain:noise figure")):
        if nf < 0:
            raise ValueError("a noise figure cannot be below 0 dB")
        total += (lin(nf) - 1) / gain if i else lin(nf)
        gain *= lin(g)
    out = {"nf_db": db(total), "gain_db": db(gain), "factor": total}
    lines = ["noise figure %.2f dB, gain %.1f dB  [STEER4]" % (out["nf_db"], out["gain_db"])]
    if bw is not None:
        pos(bw=bw)
        out["floor_dbm"] = db(1.380649e-23 * 290 * bw * 1000) + out["nf_db"]
        lines.append("noise floor at the input %.1f dBm in %s  [STEER4]" % (out["floor_dbm"], show(bw, "Hz")))
        if snr is not None:
            out["sens_dbm"] = out["floor_dbm"] + snr
            lines.append("weakest usable signal %.1f dBm" % out["sens_dbm"])
    bad = ["worse than the %.2f dB given as the limit" % need] if need is not None and out["nf_db"] > need else []
    return out, lines, bad


def intercept(stage):
    """Output IP3 of a chain, first stage first; each stage gain:output IP3 in dBm."""
    volt = power = 0.0
    gain = 0.0
    for i, (g, ip) in enumerate(stages(stage, "gain:output IP3")):
        if i:
            volt, power = volt / math.sqrt(lin(g)), power / lin(g)
        volt, power, gain = volt + 1 / math.sqrt(lin(ip)), power + 1 / lin(ip), gain + g
    out = {"oip3_dbm": -20 * math.log10(volt), "oip3_random_dbm": -10 * math.log10(power)}
    out["iip3_dbm"] = out["oip3_dbm"] - gain
    return out, ["output IP3 %.1f dBm if the products add in phase, %.1f dBm if they do not  [STEER7]" % (out["oip3_dbm"], out["oip3_random_dbm"]),
                 "input IP3 %.1f dBm in the worse case" % out["iip3_dbm"]], []


def prototype(n, ripple=None):
    """g-values of a low-pass prototype: Butterworth, or Chebyshev with this ripple in dB. Last = load."""
    a = [math.sin((2 * k - 1) * math.pi / (2 * n)) for k in range(1, n + 1)]
    if not ripple:
        return [2 * x for x in a] + [1.0]
    beta = -math.log(math.tanh(ripple / 17.3717793))
    gamma = math.sinh(beta / (2 * n))
    g = [2 * a[0] / gamma]
    for k in range(2, n + 1):
        b = gamma ** 2 + math.sin((k - 1) * math.pi / n) ** 2
        g.append(4 * a[k - 2] * a[k - 1] / (b * g[-1]))
    return g + [1.0 if n % 2 else 1 / math.tanh(beta / 4) ** 2]


def filter_(n, mhz, ohm=50.0, ripple=0.0, at=None, need=None):
    """Low-pass ladder, starting with a capacitor to ground. ripple in dB; 0 = Butterworth."""
    if n != int(n) or not 1 <= n <= 15:
        raise ValueError("n is a whole number from 1 to 15")
    pos(mhz=mhz, ohm=ohm)
    if ripple < 0:
        raise ValueError("ripple cannot be negative")
    n, w = int(n), 2 * math.pi * mhz * 1e6
    g = prototype(n, ripple)
    parts = [("C", v / (w * ohm)) if i % 2 == 0 else ("L", v * ohm / w) for i, v in enumerate(g[:-1])]
    load = ohm / g[-1]                      # an even ladder ends in a coil, so its last g is a conductance
    out = {"g": g, "parts": parts, "load": load}
    lines = ["%s %s" % (kind + str(i + 1), show(v, "F" if kind == "C" else "H")) for i, (kind, v) in enumerate(parts)]
    lines[-1] += "  [STEER2]"
    if abs(load - ohm) > 1e-6:
        lines.append("load %s, not %s: an even Chebyshev filter does not end in the same resistance  [STEER2]" % (show(load, "ohm"), show(ohm, "ohm")))
    lines.append("ideal parts, no track or pad: simulate with the real coils and the layout, then measure")
    bad = []
    if at is not None:
        pos(at=at)
        x = at / mhz
        if ripple:
            t = math.cos(n * math.acos(x)) if x <= 1 else math.cosh(n * math.acosh(x))
            out["att_db"] = db(1 + (lin(ripple) - 1) * t * t)
        else:
            out["att_db"] = db(1 + x ** (2 * n))
        lines.append("%.1f dB at %.4g MHz, from the filter's defining response" % (out["att_db"], at))
        if need is not None and out["att_db"] < need:
            bad.append("less than the %.1f dB that is needed: raise n" % need)
    return out, lines, bad


def match(rs, rl, mhz):
    """L network between two resistances. The shunt part sits on the side with the higher one."""
    pos(rs=rs, rl=rl, mhz=mhz)
    if rs == rl:
        raise ValueError("the two are equal: nothing to match")
    low, high, w = min(rs, rl), max(rs, rl), 2 * math.pi * mhz * 1e6
    q = math.sqrt(high / low - 1)
    xs, xp = low * q, high / q
    out = {"q": q, "x_series": xs, "x_shunt": xp,
           "low_pass": {"l_series": xs / w, "c_shunt": 1 / (w * xp)}, "high_pass": {"c_series": 1 / (w * xs), "l_shunt": xp / w}}
    side = "load" if rl > rs else "source"
    return out, ["Q %.2f, fixed by the two resistances  [STEER64]" % q,
                 "low-pass: %s in series, %s to ground at the %s  [STEER64]" % (show(xs / w, "H"), show(1 / (w * xp), "F"), side),
                 "high-pass: %s in series, %s to ground at the %s  [STEER64]" % (show(1 / (w * xs), "F"), show(xp / w, "H"), side),
                 "only for resistances; a reactance in the source or load must be added to these values"], []


def mismatch(vswr=None, rl=None, ohm=None, z0=50.0):
    """Reflection from VSWR, return loss in dB, or a resistance."""
    if sum(x is not None for x in (vswr, rl, ohm)) != 1:
        raise ValueError("give exactly one of vswr, rl or ohm")
    if vswr is not None:
        if not vswr >= 1:
            raise ValueError("a VSWR is 1 or more")
        gamma = (vswr - 1) / (vswr + 1)
    elif rl is not None:
        pos(rl=rl)
        gamma = 10 ** (-rl / 20)
    else:
        pos(ohm=ohm, z0=z0)
        gamma = abs(ohm - z0) / (ohm + z0)
    out = {"gamma": gamma, "vswr": (1 + gamma) / (1 - gamma), "return_loss_db": -20 * math.log10(gamma) if gamma else None,
           "loss_db": -db(1 - gamma ** 2)}
    lines = ["VSWR %.2f, return loss %s, power lost %.2f dB  [SWRA046 p9]" % (
        out["vswr"], "%.1f dB" % out["return_loss_db"] if gamma else "infinite", out["loss_db"])]
    return out, lines, ["VSWR above 2: review the matching [SWRA161 p7]"] if out["vswr"] > 2.0001 else []


def antenna(mhz, mm=None):
    """Half-wave and quarter-wave lengths in free space, and what a shorter whip costs."""
    pos(mhz=mhz)
    wave = C / (mhz * 1e6)
    out = {"half_mm": wave / 2 * 1000, "quarter_mm": wave / 4 * 1000}
    lines = ["dipole %.0f mm, quarter-wave whip %.0f mm in free space; shorter on a PCB  [SWRA046 p14]" % (out["half_mm"], out["quarter_mm"])]
    bad = []
    if mm is not None:
        pos(mm=mm)
        x = mm / 1000 / wave
        if x > 0.25:
            raise ValueError("longer than a quarter wave: these formulas stop there")
        out["r_rad"] = 395 * x * x if x < 0.125 else 1220 * x ** 2.5
        lines.append("radiation resistance %.1f ohm; a full quarter wave has 30 to 36.5 ohm  [SWRA046 p14]" % out["r_rad"])
        if out["r_rad"] < 10:
            lines.append("so low that coil and ground losses take much of the power: measure it")
    return out, lines, bad


COMMANDS = {
    "link": (link, "mhz m", "tx sens gt=0 gr=0 loss=0"),
    "ground": (ground, "mhz m ht hr", "tx sens gt=0 gr=0"),
    "field": (field, "eirp", "mhz m=3 limit"),
    "noise": (noise, "*stage", "bw snr need"),
    "intercept": (intercept, "*stage", ""),
    "filter": (filter_, "n mhz", "ohm=50 ripple=0 at need"),
    "match": (match, "rs rl mhz", ""),
    "mismatch": (mismatch, "", "vswr rl ohm z0=50"),
    "antenna": (antenna, "mhz", "mm"),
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
