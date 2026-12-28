#!/usr/bin/env python3
"""EMC and ESD numbers. Every result names the source of its formula or limit.

    python emc_calc.py limit     --mhz 150 --level 38 --cls b                      # radiated, dBuV/m (FCC Part 15)
    python emc_calc.py mains     --mhz 0.3 --level 55 --cls b                      # conducted, on the mains cable
    python emc_calc.py upto      --mhz 133                                         # how high must the test go?
    python emc_calc.py harmonics --amp 3.3 --mhz 50 --tr 1n --n 5                  # what an edge contains
    python emc_calc.py loop      --mm2 1000 --ma 0.36 --mhz 80 --volt 0.18         # field of a current loop
    python emc_calc.py cable     --ua 5 --mm 1000 --mhz 50                         # field of a cable
    python emc_calc.py esd       --kv 8 --nh 1 --vbr 6 --rdyn 0.5 --max 40         # what the chip still sees
    python emc_calc.py tvs       --bus usb2 --vrwm 5.5 --pf 0.7 --signal 3.3 --clamp 9 --absmax 12

Values take p, n, u, m, k and M. --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced or given limit is broken, 2 = the input makes no sense.
Pages and links: references/emc-method.md. Estimates to find the worst net, not a test result.
"""
import argparse
import json
import math
import re
import sys

SOURCES = {
    "FCC109": "47 CFR 15.109, Radiated emission limits (US law)",
    "FCC107": "47 CFR 15.107, Conducted limits (US law)",
    "FCC33": "47 CFR 15.33, Frequency range of radiated measurements (US law)",
    "LEMCRAD": "T. Hubing, LearnEMC, Electromagnetic Radiation (web tutorial)",
    "LEMCTIME": "T. Hubing, LearnEMC, Time/Frequency Domain (web tutorial)",
    "SLVA680": "TI SLVA680A, ESD Protection Layout Guide",
    "SLVAF82": "TI SLVAF82B, ESD and Surge Protection for USB Interfaces",
}
ETA = 376.730313668
C = 299792458.0
# upper edge in MHz, uV/m, distance in m
RADIATED = {"b": (((88, 100), (216, 150), (960, 200), (1e9, 500)), 3.0), "a": (((88, 90), (216, 150), (960, 210), (1e9, 300)), 10.0)}
# SLVAF82 p3, p5, p7, p9, p11: largest capacitance of the protection diode, in pF
BUS = {"usb1": 20, "usb2": 4, "usb5g": 0.5, "usb10g": 0.3, "usb20g": 0.25}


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


def radiated_limit(mhz, cls="b"):
    if cls not in RADIATED:
        raise ValueError("cls is a or b")
    if mhz < 30:
        raise ValueError("the radiated limits of 15.109 start at 30 MHz")
    rows, metres = RADIATED[cls]
    return 20 * math.log10(next(v for top, v in rows if mhz <= top)), metres     # at an edge the lower limit counts


def compare(e, mhz, m, cls, out, lines, bad):
    """Move the limit to the distance m, as 1/r, and compare."""
    if mhz < 30:
        lines.append("no radiated limit below 30 MHz in 15.109")
        return
    lim, at = radiated_limit(mhz, cls)
    lim += 20 * math.log10(at / m)
    out["limit"] = lim
    lines.append("class %s limit %.1f dBuV/m at %.3g m  [FCC109]" % (cls.upper(), lim, m))
    if e > lim:
        bad.append("%.1f dB above the limit [FCC109]" % (e - lim))
    elif e > lim - 6:
        lines.append("less than 6 dB below it: this estimate is not that exact")


def limit(mhz, level=None, cls="b"):
    """Radiated limit of FCC Part 15 for an unintentional radiator. level in dBuV/m."""
    pos(mhz=mhz)
    lim, m = radiated_limit(mhz, cls)
    out = {"limit": lim, "uv_m": 10 ** (lim / 20), "metre": m}
    lines = ["%.1f dBuV/m (%.0f uV/m) at %.0f m  [FCC109]" % (lim, out["uv_m"], m)]
    if level is not None:
        out["margin"] = lim - level
        lines.append("margin %.1f dB" % out["margin"])
    return out, lines, ["above the limit [FCC109]"] if level is not None and level > lim else []


def mains(mhz, level=None, cls="b"):
    """Conducted limit on the mains cable. Not for a product that only runs on batteries. level in dBuV."""
    if cls not in ("a", "b"):
        raise ValueError("cls is a or b")
    if not 0.15 <= mhz <= 30:
        raise ValueError("the conducted limits run from 0.15 to 30 MHz")
    if cls == "a":
        qp, av = (79, 66) if mhz < 0.5 else (73, 60)
    elif mhz < 0.5:
        qp = 66 - 10 * math.log10(mhz / 0.15) / math.log10(0.5 / 0.15)
        av = qp - 10
    else:
        qp, av = (56, 46) if mhz <= 5 else (60, 50)
    out = {"quasi_peak": qp, "average": av}
    lines = ["quasi-peak %.1f, average %.1f dBuV  [FCC107]" % (qp, av)]
    return out, lines, ["above the average limit: judge it with the right detector [FCC107]"] if level is not None and level > av else []


def upto(mhz):
    """The highest frequency of a radiated test, from the highest clock in the product."""
    pos(mhz=mhz)
    top = next((v for edge, v in ((1.705, 30), (108, 1000), (500, 2000), (1000, 5000)) if mhz < edge), min(5 * mhz, 40000))
    return {"mhz": top}, ["measure up to %.4g MHz  [FCC33]" % top], []


def harmonics(amp, mhz, tr, n, duty=0.5):
    """Peak size of the n-th harmonic of a trapezoid clock. tr: rise time, 0 to 100 %."""
    pos(amp=amp, mhz=mhz, tr=tr, n=n)
    if n != int(n) or not 0 < duty < 1:
        raise ValueError("n is a whole number and duty lies between 0 and 1")
    period = 1e-6 / mhz
    if tr > min(duty, 1 - duty) * period:
        raise ValueError("the edge is longer than the pulse")
    sinc = lambda x: 1.0 if x == 0 else abs(math.sin(math.pi * x) / (math.pi * x))
    v = 2 * amp * duty * sinc(n * duty) * sinc(n * tr / period)
    if v < 1e-12 * amp:
        v = 0.0
    out = {"volt": v, "mhz": n * mhz, "corner_mhz": 1 / (math.pi * tr) / 1e6}
    return out, ["harmonic %d at %.4g MHz: %s peak  [LEMCTIME]" % (n, n * mhz, show(v, "V")),
                 "above %.3g MHz the harmonics fall twice as fast; a slower edge moves this down  [LEMCTIME]" % out["corner_mhz"]], []


def loop(mm2, ma, mhz, m=3.0, volt=None, plane="yes", cls="b"):
    """Field of a small current loop. ma: peak current AT THIS frequency. volt: its voltage, for a load above 377 ohm."""
    pos(mm2=mm2, ma=ma, mhz=mhz, m=m)
    if plane not in ("yes", "no"):
        raise ValueError("plane is yes or no")
    beta = 2 * math.pi * mhz * 1e6 / C
    if math.sqrt(mm2) / 1000 > C / (mhz * 1e6) / 4:
        raise ValueError("the loop is not small against the wavelength: this formula does not hold")
    amp = ma / 1000
    if volt is not None:
        pos(volt=volt)
        amp = max(amp, volt / ETA)          # above 377 ohm the voltage sets the field, not the current
    e = amp * mm2 * 1e-6 * ETA * beta ** 2 / (4 * math.pi * m) * (2 if plane == "yes" else 1)
    out = {"dbuv_m": 20 * math.log10(e / 1e-6), "uv_m": e * 1e6}
    lines, bad = ["%.1f dBuV/m at %.3g m%s  [LEMCRAD]" % (out["dbuv_m"], m, ", with the reflection of the test floor" if plane == "yes" else "")], []
    compare(out["dbuv_m"], mhz, m, cls, out, lines, bad)
    if bad:
        bad.append("shrink the loop: twice the area is 6 dB, twice the frequency 12 dB [LEMCRAD]")
    return out, lines, bad


def cable(ua, mm, mhz, m=3.0, cls="b"):
    """Field of a cable that carries common-mode current. mm: its length."""
    pos(ua=ua, mm=mm, mhz=mhz, m=m)
    part = min(mm / 1000 / (C / (mhz * 1e6)), 0.5)      # longer than half a wave does not add in phase
    e = ETA / 2 * ua * 1e-6 * part / m * 2              # x2: the reflection of the test floor
    out = {"dbuv_m": 20 * math.log10(e / 1e-6), "uv_m": e * 1e6}
    lines, bad = ["%.1f dBuV/m at %.3g m  [LEMCRAD]" % (out["dbuv_m"], m)], []
    compare(out["dbuv_m"], mhz, m, cls, out, lines, bad)
    if bad:
        bad.append("filter or shield the cable at the connector: a few uA are enough to fail [LEMCRAD]")
    return out, lines, bad


def esd(nh, vbr, rdyn, kv=8.0, max=None):
    """Voltage behind a protection diode. nh: diode and via to ground, plus any stub to the diode."""
    if nh < 0:
        raise ValueError("nh cannot be negative")
    pos(vbr=vbr, rdyn=rdyn, kv=kv)
    amp = 30.0 * kv / 8
    out = {"amp": amp, "l_volt": nh * 1e-9 * amp / 0.8e-9}
    out["volt"] = vbr + rdyn * amp + out["l_volt"]
    lines = ["%.0f A in 0.8 ns: %.0f V, of which %.0f V only from the inductance  [SLVA680 p4]" % (amp, out["volt"], out["l_volt"]),
             "no stub and no via between the connector and the diode; its ground via right beside it  [SLVA680 p4-7]"]
    return out, lines, ["above the %.0f V given as the limit: shorten the path to ground first" % max] if max is not None and out["volt"] > max else []


def tvs(vrwm, signal, pf=None, bus=None, clamp=None, absmax=None):
    """Does this protection diode fit the line?"""
    pos(vrwm=vrwm, signal=signal)
    out, lines, bad = {}, [], []
    if vrwm < signal:
        bad.append("its working voltage is below the signal: it conducts in normal use [SLVAF82 p3]")
    if bus is not None:
        if bus not in BUS:
            raise ValueError("bus is one of " + ", ".join(sorted(BUS)))
        out["pf_max"] = BUS[bus]
        lines.append("less than %.3g pF on %s  [SLVAF82 p3-11]" % (BUS[bus], bus))
        if pf is None:
            lines.append("give its capacitance with --pf to check that")
        elif pf >= BUS[bus]:
            bad.append("%.3g pF is too much for this bus [SLVAF82 p3-11]" % pf)
    if clamp is not None and absmax is not None and clamp >= absmax:
        bad.append("it clamps above the chip's absolute maximum [SLVAF82 p3]")
    if clamp is None or absmax is None:
        lines.append("clamping voltage not compared: give --clamp and --absmax from the two datasheets  [SLVAF82 p3]")
    return out, lines or ["fits, as far as these values tell  [SLVAF82 p3]"], bad


COMMANDS = {
    "limit": (limit, "mhz", "level @cls=b"),
    "mains": (mains, "mhz", "level @cls=b"),
    "upto": (upto, "mhz", ""),
    "harmonics": (harmonics, "amp mhz tr n", "duty=0.5"),
    "loop": (loop, "mm2 ma mhz", "m=3 volt @plane=yes @cls=b"),
    "cable": (cable, "ua mm mhz", "m=3 @cls=b"),
    "esd": (esd, "nh vbr rdyn", "kv=8 max"),
    "tvs": (tvs, "vrwm signal", "pf @bus clamp absmax"),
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
