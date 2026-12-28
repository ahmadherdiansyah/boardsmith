#!/usr/bin/env python3
"""Sensor and ADC numbers. Every result names the source of its formula or limit.

    python sns_calc.py adc        --vref 3.3 --bits 12 --snr 62                    # step size, ideal and real bits
    python sns_calc.py settle     --bits 12 --rs 10k --cap 5p --radc 1k --time 1u  # is the sampling time long enough?
    python sns_calc.py jitter     --bits 12 --khz 100 --time 1n
    python sns_calc.py oversample --bits 12 --want 14 --fsig 10 --noise 1.2        # noise in LSB
    python sns_calc.py alias      --fsig 1k --fc 10k --fs 100k --order 4 --bits 12
    python sns_calc.py ntc        --r25 10k --beta 3950 --rs 10k --vdd 3.3 --temp 60 --theta 500
    python sns_calc.py rtd        --code 4194304 --bits 23 --rref 1.6k
    python sns_calc.py thermal    --ohm 100k --bw 10k                              # noise of a resistor
    python sns_calc.py budget     --term 0.5:rect --term 0.2:std --need 1          # total uncertainty

Values take p, n, u, m, k and M. --json prints plain SI units.
Exit code: 0 = fine, 1 = a sourced or given limit is broken, 2 = the input makes no sense.
Pages and links: references/sensor-method.md. Estimates, not a calibration.
"""
import argparse
import json
import math
import re
import sys

SOURCES = {
    "SLAA013": "TI SLAA013, Understanding Data Converters",
    "AN2834": "ST AN2834 rev 10, How to optimize the ADC accuracy in STM32",
    "SBAA256": "TI SBAA256B, Driving a SAR ADC Directly Without a Buffer",
    "AVR121": "Atmel AVR121, Enhancing ADC resolution by oversampling",
    "SLYT626": "B. Baker, Designing an anti-aliasing filter for ADCs, AAJ 2015",
    "SBAA275": "TI SBAA275A, A Basic Guide to RTD Measurements",
    "SLYT774": "H. Ebrahimi-Darkhaneh, Self-heating in NTC and PTC thermistors, ADJ 3Q 2019",
    "TN1297": "NIST TN 1297, Expressing the Uncertainty of Measurement Results, 1994",
    "CODATA": "CODATA value of the Boltzmann constant, exact since 2019",
}
K = 1.380649e-23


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


def whole(**values):
    for name, v in values.items():
        if v != int(v) or not 1 <= v <= 32:
            raise ValueError("%s is a whole number from 1 to 32" % name)


def adc(vref, bits, snr=None, sensor=None):
    """Step size, ideal signal to noise ratio, and the bits that a measured SNR is worth. sensor: its full swing."""
    pos(vref=vref)
    whole(bits=bits)
    out = {"lsb": vref / 2 ** bits, "snr_ideal": 6.02 * bits + 1.76}
    lines = ["one step is %s  [AN2834 p9]" % show(out["lsb"], "V"), "at best %.1f dB  [SLAA013 p15]" % out["snr_ideal"]]
    bad = []
    if snr is not None:
        pos(snr=snr)
        if snr > out["snr_ideal"] + 0.05:
            raise ValueError("no converter of this size reaches that SNR")
        out["enob"] = (snr - 1.76) / 6.02
        lines.append("%.1f dB is worth %.1f bits  [SLAA013 p15]" % (snr, out["enob"]))
    if sensor is not None:
        pos(sensor=sensor)
        out["steps"] = min(sensor, vref) / out["lsb"]
        lines.append("the sensor uses %.0f of %d steps; a lower reference or a gain stage uses more  [AN2834 p25]" % (out["steps"], 2 ** bits))
        if sensor > vref:
            bad.append("the sensor goes above the reference: its top end is lost")
    return out, lines, bad


def settle(bits, rs, cap, radc=0.0, time=None, lsb=0.5):
    """Sampling time for a source resistance. cap: the ADC's own, or the filter capacitor at its pin."""
    whole(bits=bits)
    pos(rs=rs, cap=cap, lsb=lsb)
    if radc < 0:
        raise ValueError("radc cannot be negative")
    k = math.log(2 ** bits / lsb)
    tau = (rs + radc) * cap
    out = {"k": k, "tau": tau, "time": k * tau}
    lines = ["%s = %.1f time constants, to be within %.3g LSB  [SBAA256 p2; AN2834 p17]" % (show(out["time"], "s"), k, lsb),
             "worst case: a full-scale jump, as between two channels of a multiplexer"]
    bad = []
    if time is not None:
        pos(time=time)
        out["r_max"] = max(time / k / cap - radc, 0)
        if time < out["time"]:
            bad.append("%s is too short: sample longer, or bring the source below %s [SBAA256 p2]" % (show(time, "s"), show(out["r_max"], "ohm")))
    return out, lines, bad


def jitter(bits, khz, time=None):
    """Clock jitter that a sine at full scale allows."""
    whole(bits=bits)
    pos(khz=khz)
    out = {"time": 1 / (khz * 1000 * math.pi * 2 ** (bits + 1))}
    return out, ["at most %s  [SLAA013 p13]" % show(out["time"], "s")], \
        ["%s is too much [SLAA013 p13]" % show(time, "s")] if time is not None and time > out["time"] else []


def oversample(bits, want, fsig=None, noise=None):
    """Samples to average for more bits. noise: peak-to-peak noise in LSB before averaging."""
    whole(bits=bits, want=want)
    if want <= bits:
        raise ValueError("want must be above bits")
    n = int(want - bits)
    out = {"samples": 4 ** n}
    lines = ["add %d samples and shift right by %d  [AVR121 p3]" % (4 ** n, n), "it does not repair offset, gain or linearity errors  [AVR121 p2]"]
    if fsig is not None:
        pos(fsig=fsig)
        out["fs"] = 2 * fsig * 4 ** n
        lines.append("sample at %s or faster  [AVR121 p3]" % show(out["fs"], "Hz"))
    bad = ["the noise does not move the last bit: averaging gives nothing. Add noise first [AVR121 p6]"] if noise is not None and noise < 1 else []
    if noise is None:
        lines.append("needs at least 1 LSB of noise on the input: look at the raw codes first  [AVR121 p6]")
    return out, lines, bad


def alias(fsig, fc, fs, order, bits):
    """Butterworth filter in front of an ADC: error at the signal, and what still folds back."""
    pos(fsig=fsig, fc=fc, fs=fs)
    whole(bits=bits, order=order)
    if fs <= 2 * fsig:
        raise ValueError("the sample rate must be more than twice the signal frequency")
    drop = lambda f: 10 * math.log10(1 + (f / fc) ** (2 * order))
    out = {"error_db": drop(fsig), "fold_db": drop(fs - fsig)}
    out["error_lsb"] = 2 ** bits * (1 - 10 ** (-out["error_db"] / 20))
    lines = ["an ideal filter takes %.3g LSB of a full-scale signal" % out["error_lsb"],
             "a simulated circuit with a real op-amp lost 1 LSB of 12 bits already at fc / 10  [SLYT626 p2]",
             "what comes from %s onto the signal is %.0f dB weaker; %.0f dB hides a full-scale one" % (show(fs - fsig, "Hz"), out["fold_db"], 6.02 * bits + 1.76),
             "each op-amp stage needs a gain bandwidth of 100 x Q x gain x fc  [SLYT626 p3]"]
    bad = ["more than 1 LSB: raise fc or correct it in software [SLYT626 p1-2]"] if out["error_lsb"] > 1 else []
    if fc < 10 * fsig * 0.999:
        lines.append("fc is below 10 times the signal: check the real circuit, not only this number  [SLYT626 p2]")
    return out, lines, bad


def ntc(r25, beta, rs, vdd, temp, theta=None, need=None):
    """NTC in a divider (rs to vdd, NTC to ground): voltage, slope, self-heating. theta in C per W."""
    pos(r25=r25, beta=beta, rs=rs, vdd=vdd)
    if temp <= -273.15:
        raise ValueError("below absolute zero")
    t = temp + 273.15
    r = r25 * math.exp(beta * (1 / t - 1 / 298.15))
    out = {"ohm": r, "volt": vdd * r / (r + rs), "watt": r * (vdd / (r + rs)) ** 2}
    out["v_per_c"] = -vdd * rs / (r + rs) ** 2 * r * beta / t ** 2
    lines = ["%s, %s, %s per C  [SLYT774 p2-3]" % (show(r, "ohm"), show(out["volt"], "V"), show(out["v_per_c"], "V"))]
    bad = []
    if theta is not None:
        pos(theta=theta)
        out["heat_c"] = out["watt"] * theta
        lines.append("it warms itself by %.2g C  [SLYT774 p4]" % out["heat_c"])
        if need is not None and out["heat_c"] > need:
            bad.append("more than the %.3g C given as the limit: larger rs, lower voltage, or power it only while measuring [SLYT774 p3-4]" % need)
    lines.append("one beta value fits only near its two test temperatures; use the maker's table for a wide range")
    return out, lines, bad


def rtd(code, bits, rref):
    """Ratiometric RTD: resistance from the code. bits: 23 for a 24-bit two-sided converter."""
    pos(code=code, rref=rref)
    whole(bits=bits)
    if code > 2 ** bits:
        raise ValueError("the code is larger than the converter's range")
    out = {"ohm": code * rref / 2 ** bits}
    return out, ["%.5g ohm; the excitation current cancels, the reference resistor does not  [SBAA275 p5]" % out["ohm"]], []


def thermal(ohm, bw, temp=25.0, lsb=None):
    """Noise of a resistor, RMS. Nothing in the circuit after it can remove it."""
    pos(ohm=ohm, bw=bw)
    if temp <= -273.15:
        raise ValueError("below absolute zero")
    out = {"volt": math.sqrt(4 * K * (temp + 273.15) * ohm * bw)}
    bad = ["more than half a step"] if lsb is not None and out["volt"] > lsb / 2 else []
    return out, ["%s RMS  (Johnson noise, 4kTRB) [CODATA]" % show(out["volt"], "V")], bad


def budget(term, need=None):
    """Combine error terms. value:rect for a datasheet limit, value:std for a standard deviation."""
    total = 0.0
    parts = []
    for item in term or []:
        value, _, kind = item.partition(":")
        try:
            v = abs(number(value))
        except argparse.ArgumentTypeError as e:
            raise ValueError(str(e))
        if kind not in ("rect", "std"):
            raise ValueError("write a term as value:rect or value:std")
        parts.append(v / math.sqrt(3) if kind == "rect" else v)
    if not parts:
        raise ValueError("give at least one --term")
    total = math.sqrt(sum(p * p for p in parts))
    out = {"standard": total, "expanded": 2 * total, "largest": parts.index(max(parts)) + 1}
    lines = ["standard uncertainty %.3g; +/- %.3g covers about 95 %%  [TN1297 p8-10]" % (total, 2 * total),
             "term %d is the largest: work on that one first" % out["largest"],
             "all terms in the same unit, independent, and no known error left uncorrected  [TN1297 p8-9]"]
    return out, lines, ["wider than the +/- %.3g that is needed" % need] if need is not None and out["expanded"] > need else []


COMMANDS = {
    "adc": (adc, "vref bits", "snr sensor"),
    "settle": (settle, "bits rs cap", "radc=0 time lsb=0.5"),
    "jitter": (jitter, "bits khz", "time"),
    "oversample": (oversample, "bits want", "fsig noise"),
    "alias": (alias, "fsig fc fs order bits", ""),
    "ntc": (ntc, "r25 beta rs vdd temp", "theta need"),
    "rtd": (rtd, "code bits rref", ""),
    "thermal": (thermal, "ohm bw", "temp=25 lsb"),
    "budget": (budget, "*term", "need"),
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
