#!/usr/bin/env python3
"""Self-check of emc_calc.py. Exit 0 = pass. Standard library only.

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
import emc_calc as c  # noqa: E402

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
d = c.loop(1000, 0.36, 80, volt=0.18, plane="no")[0]
close("LEMCRAD loop of 5 x 2 cm at 80 MHz", d["uv_m"], 13.4, 0.02)
close("LEMCRAD the same in dB", d["dbuv_m"], 22.5, 0.01)
close("LEMCRAD with the test floor", c.loop(1000, 0.36, 80, volt=0.18)[0]["dbuv_m"], 28.5, 0.01)
close("LEMCRAD below 377 ohm the current counts", c.loop(1000, 1, 80, volt=0.05)[0]["uv_m"], c.loop(1000, 1, 80)[0]["uv_m"], 1e-9)
for tr, rows in ((0.8e-9, ((1, .64), (3, .21), (5, .12), (11, .04))), (1.6e-9, ((1, .63), (3, .19), (5, .10), (11, .008)))):
    for n, v in rows:
        true("LEMCTIME 50 MHz, 1 V, harmonic %d at tr %.1f ns" % (n, tr * 1e9), abs(c.harmonics(1, 50, tr, n)[0]["volt"] - v) <= (0.0055 if v > .01 else 0.0006))
d = c.esd(0.25, 6, 0.5)[0]
close("SLVA680 p4: 0.25 nH gives about 10 V", d["l_volt"], 10, 0.07)
close("SLVA680 p4: 8 kV is 30 A", d["amp"], 30, 1e-9)
# ------------------------------------------------------------ the law's tables
for mhz, cls, uv in ((30, "b", 100), (88, "b", 100), (88.1, "b", 150), (216, "b", 150), (500, "b", 200), (960, "b", 200), (2000, "b", 500),
                     (50, "a", 90), (100, "a", 150), (300, "a", 210), (3000, "a", 300)):
    close("FCC109 class %s at %s MHz" % (cls, mhz), c.limit(mhz, cls=cls)[0]["uv_m"], uv, 1e-6)
for mhz, cls, qp, av in ((0.15, "b", 66, 56), (0.5, "b", 56, 46), (3, "b", 56, 46), (10, "b", 60, 50), (0.2, "a", 79, 66), (0.5, "a", 73, 60), (20, "a", 73, 60)):
    d = c.mains(mhz, cls=cls)[0]
    close("FCC107 class %s at %s MHz" % (cls, mhz), d["quasi_peak"] * 1000 + d["average"], qp * 1000 + av, 1e-6)
for mhz, top in ((1, 30), (50, 1000), (133, 2000), (600, 5000), (2400, 12000), (10000, 40000)):
    close("FCC33 clock of %s MHz" % mhz, c.upto(mhz)[0]["mhz"], top, 1e-9)
# ------------------------------------------------------------ worked by hand
close("cable of half a wave", c.cable(5, 3000, 50)[0]["uv_m"], 376.73 / 2 * 5 * 0.5 / 3 * 2, 1e-4)
close("loop: twice the frequency is 12 dB", c.loop(100, 1, 200)[0]["dbuv_m"] - c.loop(100, 1, 100)[0]["dbuv_m"], 12.04, 1e-3)
close("a class A limit moved from 10 m to 3 m", c.loop(100, 1, 200, cls="a")[0]["limit"], 20 * math.log10(150 * 10 / 3), 1e-6)
true("an even harmonic of a square clock vanishes", c.harmonics(1, 50, 0.8e-9, 2)[0]["volt"] == 0)
# ------------------------------------------------------------ limits and nonsense
exits("limit --mhz 150 --level 50", 1)
exits("mains --mhz 1 --level 40", 0)
exits("mains --mhz 1 --level 50", 1)
exits("loop --mm2 1000 --ma 20 --mhz 80", 1)
exits("cable --ua 5 --mm 1000 --mhz 100", 1)
exits("cable --ua 0.2 --mm 1000 --mhz 100", 0)
exits("esd --nh 3 --vbr 6 --rdyn 0.5 --max 40", 1)
exits("tvs --vrwm 3.3 --signal 5", 1)
exits("tvs --vrwm 5 --signal 3.3 --bus usb2 --pf 15", 1)
exits("tvs --vrwm 5 --signal 3.3 --bus usb2 --pf 1", 0)
exits("tvs --vrwm 5 --signal 3.3 --clamp 15 --absmax 6", 1)
exits("tvs --vrwm 5 --signal 3.3 --bus usb9", 2)
exits("limit --mhz 150 --cls c", 2)
refuses("radiated limit below 30 MHz", c.limit, mhz=10)
refuses("conducted limit above 30 MHz", c.mains, mhz=50)
refuses("a loop that is not small", c.loop, mm2=1e6, ma=1, mhz=500)
refuses("edge longer than the pulse", c.harmonics, amp=1, mhz=100, tr=8e-9, n=1)
refuses("negative inductance", c.esd, nh=-1, vbr=6, rdyn=1)
# ------------------------------------------------------------ every remaining number
near = "less than 6 dB below"
d = c.cable(1, 1000, 100)[0]
close("cable of a third of a wave", d["uv_m"], 376.73 / 2 * 1e-6 * (1 / 2.99792) / 3 * 2 * 1e6, 1e-4)
close("cable in dB", d["dbuv_m"], 20 * math.log10(d["uv_m"]), 1e-9)
true("near the limit it says so", near in cli("cable --ua 2.2 --mm 1000 --mhz 100")[1] and near not in cli("cable --ua 1.5 --mm 1000 --mhz 100")[1] and near not in cli("cable --ua 5 --mm 1000 --mhz 100")[1])
true("the excess is printed", "%.1f dB above the limit" % (c.cable(5, 1000, 100)[0]["dbuv_m"] - c.limit(100)[0]["limit"]) in cli("cable --ua 5 --mm 1000 --mhz 100")[1])
exits("loop --mm2 39000 --ma 1 --mhz 380", 2)
exits("loop --mm2 36000 --ma 1 --mhz 380", 1)
close("harmonics corner", c.harmonics(1, 50, 1e-9, 1)[0]["corner_mhz"], 318.31, 1e-4)
close("harmonics: 30 % duty", c.harmonics(1, 10, 1e-9, 2, 0.3)[0]["volt"], 0.6 * math.sin(0.6 * math.pi) / (0.6 * math.pi) * math.sin(0.02 * math.pi) / (0.02 * math.pi), 1e-9)
close("mains between the corners", c.mains(0.3)[0]["quasi_peak"], 60.24, 1e-3)
for mhz, qp in ((4.9, 56), (5, 56), (5.1, 60)):
    close("mains at %s MHz" % mhz, c.mains(mhz)[0]["quasi_peak"], qp, 1e-9)
for mhz, top in ((1.7, 30), (1.71, 1000), (107, 1000), (108, 2000), (499, 2000), (500, 5000), (999, 5000), (1000, 5000), (7900, 39500), (8100, 40000)):
    close("FCC33 edge at %s MHz" % mhz, c.upto(mhz)[0]["mhz"], top, 1e-9)
for bus, pf in (("usb1", 20), ("usb2", 4), ("usb5g", 0.5), ("usb10g", 0.3), ("usb20g", 0.25)):
    exits("tvs --vrwm 5 --signal 3.3 --bus %s --pf %s" % (bus, pf * 0.98), 0)
    exits("tvs --vrwm 5 --signal 3.3 --bus %s --pf %s" % (bus, pf), 1)
close("harmonics scale with the voltage", c.harmonics(3.3, 50, 1e-9, 1)[0]["volt"], 3.3 * c.harmonics(1, 50, 1e-9, 1)[0]["volt"], 1e-9)
true("harmonics prints the frequency", "harmonic 3 at 150 MHz" in cli("harmonics --amp 1 --mhz 50 --tr 1n --n 3")[1])
close("esd voltage from the inductance", c.esd(1, 6, 0.5)[0]["l_volt"], 37.5, 1e-9)
exits("loop --mm2 100 --ma 1 --mhz 29", 0)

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

code_text = open(os.path.join(ROOT, "scripts", "emc_calc.py"), encoding="utf-8").read()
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
