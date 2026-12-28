#!/usr/bin/env python3
"""Self-check of mot_calc.py. Exit 0 = pass. Standard library only.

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
import mot_calc as c  # noqa: E402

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
close("DRV8870 p9: trip current", c.trip(0.15, 3.3)[0]["trip"], 2.2, 1e-6)
close("DRV8870 p12: sense resistor", c.trip(0.2, rms=1.5)[0]["watt"], 0.45, 1e-6)
d = c.driver(0.8, 0.72, 48, 58)[0]
close("DRV8870 p16: heat", d["watt"], 0.46, 0.003)
close("DRV8870 p16: junction", d["tj"], 80, 0.003)
close("SLVA959 p32: 20 A in 1 mohm", c.trip(0.001, rms=20)[0]["watt"], 0.4, 1e-9)
close("SLVA959 p32: its signal", c.trip(0.001, rms=20)[0]["volt"], 0.02, 1e-9)
close("SLVAF66 p10: 17 nC in 100 ns", c.gate(17e-9, 100e-9)[0]["amp"], 0.170, 1e-6)
close("SLVAF66 p10: 17 nC in 300 ns", c.gate(17e-9, 300e-9)[0]["amp"], 0.056, 0.02)
close("SLVA714 p7: 44 nC, 6 MOSFETs, 45 kHz", c.gate(6.9e-9, 46e-9, 44e-9, 45, 6)[0]["average"], 11.88e-3, 1e-6)
# ------------------------------------------------------------ the formulas, worked by hand
close("SLUA618 p14 eq 14", c.fet(10, 5e-3, 24, 100e-9, 100e-9, 20)[0]["switching"], 24 * 10 * 100e-9 * 20e3, 1e-9)
close("SLUA618 p22 eq 22", c.turnon(2, 100e-12, 10000, tj=125)[0]["ohm_max"], (2 - 0.7) / (100e-12 * 1e10), 1e-9)
d = c.bootstrap(44e-9, 12, 0.6, 2.2, 100e-9)[0]
close("SLUA887 p3 eq 1-2", d["boot"], 440e-9 / 11.4, 1e-9)
close("SLUA887 p4 eq 5", d["supply"], 1e-6, 1e-9)
close("SLUA887 p6 eq 9", d["peak"], 11.4 / 2.2, 1e-9)
d = c.snubber(100, 500)[0]
close("SLPA010 p12: the two ways to R agree", d["ohm"], 0.5 * math.sqrt(d["henry"] / 500e-12), 1e-9)
close("SLPA010 p12: L and C ring at the measured frequency", 1 / (2 * math.pi * math.sqrt(d["henry"] * 500e-12)), 100e6, 1e-9)
close("pump: energy balance", 0.5 * 100e-6 * (c.pump(100e-6, 24, 5, 1e-3)[0]["volt"] ** 2 - 24 ** 2), 0.0125, 1e-9)
# snubber heat against a simulated RC driven by a square wave: C V^2 per period
cap, r, v, heat, dt = 1e-9, 1.6, 0.0, 0.0, 1.6e-9 / 2000
for target in (24.0, 0.0):
    for _ in range(40000):
        i = (target - v) / r
        heat += i * i * r * dt
        v += i * dt / cap
close("snubber heat per period", c.snubber(100, 500, 24, 20)[0]["watt"] / 20e3, heat, 0.002)
# ------------------------------------------------------------ limits and nonsense
exits("stall --vm 12 --ohm 10 --limit 3.6", 0)
exits("stall --vm 12 --ohm 1 --limit 3.6", 1)
exits("driver --amp 2 --rds 0.8 --theta 48 --ta 60 --tjmax 150", 1)
exits("trip --vref 3.3 --ohm 0.2 --start 2", 1)
exits("trip --ohm 0.2 --rms 1.5 --watt 0.25", 1)
exits("trip --ohm 0.2", 2)
exits("turnon --vth 1.5 --cgd 100p --slew 1000 --ohm 20", 1)
exits("bootstrap --qg 44n --vdd 12 --cap 10n", 1)
exits("pump --l 10m --amp 5 --cap 100u --vm 24 --max 35", 1)
exits("pump --cap 100u --vm 24", 2)
exits("pump --cap 100u --vm 24 --l 1m", 2)
exits("gate --qgd 17n --time 100n --qg 44n", 2)
exits("fet --amp 30 --rds 5m --vds 48 --on 200n --off 200n --khz 20 --theta 40 --tjmax 150", 1)
refuses("100 % duty with a bootstrap", c.bootstrap, qg=44e-9, vdd=12, duty=1)
refuses("no threshold left", c.turnon, vth=0.4, cgd=1e-10, slew=100, tj=125)
refuses("no resistance", c.stall, vm=12, ohm=0)
# ------------------------------------------------------------ every remaining number
d = c.fet(10, 5e-3, 24, 100e-9, 50e-9, 20, 40, duty=0.4)[0]
close("fet conduction with a duty", d["conduction"], 0.2, 1e-9)
close("fet switching with two times", d["switching"], 24 * 10 * 75e-9 * 20e3, 1e-9)
close("fet junction from 25 C", d["tj"], 25 + 40 * (0.2 + 0.36), 1e-9)
d = c.gate(17e-9, 100e-9, 50e-9, 20, vdrv=12)[0]
close("gate supply, one MOSFET by default", d["average"], 1e-3, 1e-9)
close("gate power", d["watt"], 12e-3, 1e-9)
close("driver at 25 C by default", c.driver(1, 1, 50)[0]["tj"], 75, 1e-9)
d = c.turnon(1.5, 100e-12, 1000)[0]
close("turnon at 100 C by default", d["vth_hot"], 0.975, 1e-9)
close("turnon in V/us", d["ohm_max"], 9.75, 1e-9)
d = c.bootstrap(44e-9, 12, ohm=2.2, cap=100e-9)[0]
close("bootstrap energy", d["joule"], 0.5 * 100e-9 * 11.4 ** 2, 1e-9)
close("bootstrap time constant at half duty", d["tau"], 2.2 * 100e-9 / 0.5, 1e-9)
close("bootstrap with another duty", c.bootstrap(44e-9, 12, ohm=2.2, cap=100e-9, duty=0.25)[0]["tau"], 880e-9, 1e-9)
d = c.snubber(100, 500)[0]
close("snubber smallest capacitor", d["cap_min"], 250e-12, 1e-9)
close("snubber largest capacitor", d["cap_max"], 1e-9, 1e-9)
true("snubber prints both", "250 pF to 1 nF" in cli("snubber --mhz 100 --pf 500")[1])
close("trip with another gain", c.trip(0.1, 1.0, 5)[0]["trip"], 2, 1e-9)
exits("trip --vref 3.3 --ohm 0.15 --start 2.1", 0)
exits("trip --ohm 0.2 --rms 1.5 --watt 0.5", 0)
exits("driver --amp 1 --rds 1 --theta 50 --tjmax 76", 0)
exits("driver --amp 1 --rds 1 --theta 50 --tjmax 74", 1)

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

code_text = open(os.path.join(ROOT, "scripts", "mot_calc.py"), encoding="utf-8").read()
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
