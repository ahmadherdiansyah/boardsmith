#!/usr/bin/env python3
"""Self-check of sns_calc.py. Exit 0 = pass. Standard library only.

Compares it with the worked examples printed in its sources, checks that it refuses nonsense,
and that every source it names is listed in the reference with a link.
"""
import contextlib
import io
import json
import math
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import sns_calc as c  # noqa: E402

fails, count = [], [0]


def true(name, ok):
    count[0] += 1
    if not ok:
        fails.append(name)


def close(name, got, want, rel=0.01):
    true("%s: got %s, want %s" % (name, got, want), got is not None and abs(got - want) <= rel * abs(want) + 1e-12)


def refuses(name, fn, **k):
    try:
        fn(**k)
    except ValueError:
        return true(name, True)
    true(name + ": accepted nonsense", False)


def cli(line):
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
        try:
            code = c.main(shlex.split(line))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue() + err.getvalue()


def exits(line, want):
    code, text = cli(line)
    true("%s: exit %s, want %s\n%s" % (line, code, want, text), code == want)


# ------------------------------------------------------------ worked examples
close("AN2834 p10: 12 bits at 3.3 V", c.adc(3.3, 12)[0]["lsb"], 805.6e-6, 0.001)
close("SLAA013 p15: 12 bits", c.adc(3.3, 12)[0]["snr_ideal"], 74, 0.001)
close("SBAA256 p2: 14 bits need 11 time constants, rounded up", math.ceil(c.settle(14, 10e3, 680e-12)[0]["k"]), 11, 1e-9)
true("SBAA256 p2: 74.8 us is enough", c.settle(14, 10e3, 680e-12, time=74.8e-6)[2] == [])
true("SBAA256 p3: at 100 ksps it is not", c.settle(14, 10e3, 680e-12, time=9.7e-6)[2] != [])
close("AVR121 p3: 2 more bits", c.oversample(10, 12)[0]["samples"], 16, 1e-9)
d = c.ntc(10e3, 3950, 2e3, 3.3, 25, 500)[0]
close("SLYT774 p4 eq 6 and 7", d["heat_c"], 10e3 * (3.3 / 12e3) ** 2 * 500, 1e-6)
close("SLAA013 p13", c.jitter(8, 1000)[0]["time"], 1 / (1e6 * math.pi * 512), 1e-9)
close("SLYT626 p1: 1 LSB of 12 bits is -2.12 mdB", 20 * math.log10(4095 / 4096), -2.12e-3, 0.002)
close("SBAA275 p5: half of the range", c.rtd(2 ** 22, 23, 1600)[0]["ohm"], 800, 1e-9)
close("TN1297 p8: rectangular", c.budget(["1:rect"])[0]["standard"], 1 / math.sqrt(3), 1e-9)
close("TN1297: root of the squares, k = 2", c.budget(["3:std", "4:std"])[0]["expanded"], 10, 1e-9)
# ------------------------------------------------------------ worked by hand
close("NTC at 25 C is r25", c.ntc(10e3, 3950, 10e3, 3.3, 25)[0]["ohm"], 10e3, 1e-9)
a, b = (c.ntc(10e3, 3950, 10e3, 3.3, t)[0] for t in (59.99, 60.01))
close("NTC slope", a["v_per_c"], (b["volt"] - a["volt"]) / 0.02, 1e-3)
close("1 kohm in 1 Hz at 27 C", c.thermal(1000, 1, 27)[0]["volt"], 4.07e-9, 0.002)
close("Butterworth: -3 dB at fc", c.alias(10e3, 10e3, 100e3, 4, 12)[0]["error_db"], 3.01, 0.001)
close("Butterworth: fold", c.alias(1e3, 10e3, 100e3, 2, 12)[0]["fold_db"], 40 * math.log10(9.9), 1e-3)
close("enob", c.adc(3.3, 12, snr=62)[0]["enob"], (62 - 1.76) / 6.02, 1e-9)
# settle against a simulated RC
v, tau, steps = 1.0, 11e3 * 5e-12, 200000
t_end = c.settle(12, 10e3, 5e-12, 1e3)[0]["time"]
for _ in range(steps):
    v -= v * t_end / steps / tau
close("settle: simulation leaves half an LSB", v, 0.5 / 4096, 0.001)
# ------------------------------------------------------------ limits and nonsense
exits("settle --bits 12 --rs 100k --cap 8p --time 1u", 1)
exits("oversample --bits 12 --want 14 --noise 0.2", 1)
exits("oversample --bits 12 --want 12", 2)
exits("alias --fsig 5k --fc 10k --fs 100k --order 2 --bits 12", 1)
exits("adc --vref 3.3 --bits 12 --sensor 5", 1)
exits("adc --vref 3.3 --bits 12 --sensor 0.3", 0)
exits("adc --vref 3.3 --bits 8 --snr 80", 2)
exits("ntc --r25 10k --beta 3950 --rs 1k --vdd 5 --temp 25 --theta 500 --need 0.1", 1)
exits("thermal --ohm 1M --bw 1M --lsb 100u", 1)
exits("budget --term 1:rect --need 1", 1)
exits("budget --term 1", 2)
exits("budget --term x:rect", 2)
refuses("12.5 bits", c.adc, vref=3.3, bits=12.5)
refuses("sampling below twice the signal", c.alias, fsig=1e3, fc=1e4, fs=1.5e3, order=2, bits=12)
refuses("code too large", c.rtd, code=300, bits=8, rref=1000)
refuses("below absolute zero", c.ntc, r25=1e4, beta=3950, rs=1e4, vdd=3.3, temp=-300)
# ------------------------------------------------------------ every remaining number
d = c.alias(5e3, 10e3, 100e3, 1, 12)[0]
close("alias: loss at half the corner, in LSB", d["error_lsb"], 4096 * (1 - 1 / math.sqrt(1.25)), 1e-9)
real = "check the real circuit"
true("alias: a corner close to the signal", real in cli("alias --fsig 1k --fc 9.9k --fs 100k --order 4 --bits 12")[1] and real not in cli("alias --fsig 1k --fc 10k --fs 100k --order 4 --bits 12")[1])
true("alias prints the range of the converter", "74 dB hides" in cli("alias --fsig 1k --fc 10k --fs 100k --order 4 --bits 12")[1])
d = c.adc(3.3, 12, sensor=1.1)[0]
close("adc steps used", d["steps"], 4096 / 3, 1e-9)
true("adc prints them", "1365 of 4096" in cli("adc --vref 3.3 --bits 12 --sensor 1.1")[1])
exits("adc --vref 3.3 --bits 12 --snr 74", 0)
exits("adc --vref 3.3 --bits 12 --snr 74.2", 2)
close("oversample rate", c.oversample(12, 14, fsig=10)[0]["fs"], 320, 1e-9)
exits("oversample --bits 12 --want 14 --noise 1", 0)
exits("oversample --bits 12 --want 14 --noise 0.95", 1)
d = c.settle(12, 10e3, 5e-12, 1e3, 0.2e-6)[0]
close("settle: largest source", d["r_max"], 0.2e-6 / math.log(8192) / 5e-12 - 1e3, 1e-9)
close("settle: that source just fits", c.settle(12, d["r_max"], 5e-12, 1e3)[0]["time"], 0.2e-6, 1e-9)
exits("jitter --bits 12 --khz 100 --time 380p", 0)
exits("jitter --bits 12 --khz 100 --time 400p", 1)
close("thermal at 25 C by default", c.thermal(1000, 1)[0]["volt"], math.sqrt(4 * 1.380649e-23 * 298.15 * 1000), 1e-9)
exits("thermal --ohm 100k --bw 10k --lsb 9u", 0)
exits("thermal --ohm 100k --bw 10k --lsb 7u", 1)
true("budget names the largest term", c.budget(["1:std", "3:std", "2:std"])[0]["largest"] == 2 and "term 2 is the largest" in cli("budget --term 1:std --term 3:std --term 2:std")[1])
true("budget prints twice the sum", "+/- 10 covers" in cli("budget --term 3:std --term 4:std")[1])
close("NTC voltage", c.ntc(10e3, 3950, 20e3, 3.3, 25)[0]["volt"], 1.1, 1e-9)

# ------------------------------------------------------------ the same for every calculator
exits("nothing", 2)
for name, (fn, need, extra) in c.COMMANDS.items():
    true("%s: help" % name, cli(name + " --help")[0] == 0)
examples = [x.split("#")[0].split(None, 2)[2] for x in c.__doc__.splitlines() if x.strip().startswith("python ")]
true("every command has an example", {x.split()[0] for x in examples} == set(c.COMMANDS))
for line in examples:
    code, text = cli(line)
    true("example %s: exit %s\n%s" % (line, code, text), code in (0, 1) and (code == 1) == ("! " in text))
    code, text = cli(line + " --json")
    true("example as json: " + line, isinstance(json.loads(text), dict) and "NaN" not in text)

code_text = open(os.path.join(ROOT, "scripts", "sns_calc.py"), encoding="utf-8").read()
ref_dir = os.path.join(ROOT, "references")
ref = "".join(open(os.path.join(ref_dir, f), encoding="utf-8").read() for f in os.listdir(ref_dir))
listed = set(re.findall(r"^\| ([A-Z][A-Z0-9]+) \| .*https?://", ref, re.M))
for key in c.SOURCES:
    true("%s is in the sources table with a link" % key, key in listed)
    true("%s is used by the calculator" % key, len(re.findall(r"\b%s\b" % key, code_text)) > 1)
cited = set(re.findall(r"\[([A-Z][A-Z0-9]+)(?=[ \];])", ref)) | set(re.findall(r"; ([A-Z][A-Z0-9]+) (?:p|sec|ch)", ref))
cited -= {"KEY"}
true("every citation in the reference has a source: %s" % sorted(cited - listed), cited <= listed)
true("every source in the table is cited: %s" % sorted(k for k in listed if len(re.findall(r"\b%s\b" % k, ref + code_text)) < 2),
     all(len(re.findall(r"\b%s\b" % k, ref + code_text)) > 1 for k in listed))
skill = open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8").read()
for line in re.findall(r"^python3 \$C (.*)$", skill, re.M):
    line = line.split("#")[0]
    code, text = cli(line)
    true("SKILL.md command runs: %s\n%s" % (line, text), code in (0, 1))
for link in re.findall(r"\]\(((?:references|scripts|examples)/[^)#]+)", skill):
    true("SKILL.md link %s" % link, os.path.exists(os.path.join(ROOT, link)))

for f in fails:
    print("FAIL", f)
print("%d checks, %d failed" % (count[0], len(fails)))
sys.exit(1 if fails else 0)
