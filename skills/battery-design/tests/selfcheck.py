#!/usr/bin/env python3
"""Self-check of bat_calc.py. Exit 0 = pass. Standard library only.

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
import bat_calc as c  # noqa: E402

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
close("AN947 p11 heat", c.heat(5.25, 2.85 + 0.120, 1091)[0]["watt"], 2.487, 0.002)
d = c.runtime(950, ["500m:1"], use=105 / 114)[0]
close("AN1149 p7: 950 mAh at 500 mA gave 105 minutes", d["hours"] * 60, 105, 0.001)
d = c.charge(1000, 500)[0]
close("AN947 p4 precharge 0.1 C", d["precharge_ma"], 100, 1e-9)
close("AN947 p7 end current", d["end_ma"][0], 70, 1e-9)
# ------------------------------------------------------------ worked by hand
d = c.runtime(1000, ["250m:2", "50u:58"], 0.8)[0]
close("average current", d["average_a"], (0.25 * 2 + 50e-6 * 58) / 60, 1e-9)
close("hours", d["hours"], 0.8 / d["average_a"], 1e-9)
close("idle", c.idle(1000, 1000)[0]["days"], 1000 / 24, 1e-9)
close("sag", c.sag(3.6, 0.15, 2)[0]["volt"], 3.3, 1e-9)
# ------------------------------------------------------------ limits
exits("charge --mah 1000 --ma 1000", 0)
exits("charge --mah 1000 --ma 1200", 1)
exits("charge --mah 1000 --ma 300 --temp 5", 0)
exits("charge --mah 1000 --ma 700 --temp 5", 1)
exits("charge --mah 1000 --ma 100 --temp=-1", 1)
exits("charge --mah 1000 --ma 100 --temp 50", 1)
exits("charge --mah 1000 --ma 100 --temp 50 --volt 4.05", 0)
exits("charge --mah 1000 --ma 100 --temp 65 --volt 4.05", 1)
exits("charge --mah 1000 --ma 100 --volt 4.35", 1)
exits("charge --mah 1000 --ma 100 --volt 4.35 --rated 4.35", 0)
exits("protect --over 4.3 --under 2.4", 1)
exits("protect --over 4.1 --under 2.4 --cutoff 3", 1)
exits("protect --over 4.5 --under 2.4 --cutoff 3", 1)
exits("protect --over 4.3 --under 1.5 --cutoff 3", 1)
exits("protect --over 4.3 --under 3.0 --cutoff 2.9", 1)
exits("runtime --mah 1000 --load 1:1 --need 5", 1)
exits("sag --v 3.4 --ohm 0.2 --amp 2 --vmin 3.3", 1)
exits("runtime --mah 1000 --load 250m", 2)
exits("runtime --mah 1000 --load 0:5", 2)
exits("runtime --mah 1000 --load=-1:5", 2)
refuses("use in percent", c.runtime, mah=1000, load=["1:1"], use=80)
refuses("charger input below the battery", c.heat, vin=4, vbat=4.2, ma=100)
refuses("protection upside down", c.protect, over=2, under=4)
refuses("empty battery", c.idle, mah=0, ua=1)
# ------------------------------------------------------------ every threshold from both sides
true("charge defaults: 25 C, 4.2 V", c.charge(1000, 500)[2] == [] and c.charge(1000, 500, volt=4.21)[2] != [])
exits("charge --mah 1000 --ma 1020", 1)
exits("charge --mah 1000 --ma 500 --temp 9", 0)
exits("charge --mah 1000 --ma 510 --temp 9", 1)
exits("charge --mah 1000 --ma 510 --temp 10", 0)
exits("charge --mah 1000 --ma 100 --temp 45", 0)
exits("charge --mah 1000 --ma 100 --temp 46", 1)
exits("charge --mah 1000 --ma 100 --temp 60 --volt 4.06", 0)
exits("charge --mah 1000 --ma 100 --temp 50 --volt 4.07", 1)
close("AN947 p7 end current, upper", c.charge(1000, 500)[0]["end_ma"][1], 100, 1e-9)
close("c rate", c.charge(2000, 500)[0]["c_rate"], 0.25, 1e-9)
low = "costs 8 to 9 %"
true("undercharge is reported below 1 %", low in cli("charge --mah 1000 --ma 100 --volt 4.15")[1] and low not in cli("charge --mah 1000 --ma 100 --volt 4.17")[1])
d = c.protect(4.3, 2.4, cutoff=3.0)[0]
close("protect: above the charger", d["above_charger"], 0.1, 1e-9)
close("protect: below the cutoff", d["below_cutoff"], 0.6, 1e-9)
exits("protect --over 4.35 --under 2.0 --cutoff 2.8", 0)
exits("protect --over 4.37 --under 2.0 --cutoff 2.8", 1)
exits("protect --over 4.35 --under 1.95 --cutoff 2.8", 1)
exits("protect --over 4.35 --under 2.0 --cutoff 2.75", 1)
exits("protect --over 4.48 --under 2.4 --cutoff 3 --vcharge 4.35", 0)
exits("protect --over 4.6 --under 2.4 --cutoff 3 --vcharge 4.35", 1)
d = c.heat(5, 3, 500, 50)[0]
close("heat junction from 25 C", d["tj"], 75, 1e-9)
exits("heat --vin 5 --vbat 3 --ma 500 --theta 50 --tjmax 74", 1)
exits("heat --vin 5 --vbat 3 --ma 500 --theta 50 --tjmax 76", 0)
close("runtime default share", c.runtime(1000, ["100m:1"])[0]["hours"], 8, 1e-9)
true("runtime prints hours, days and share", "48 hours = 2 days with 48 %" in cli("runtime --mah 1000 --load 10m:1 --use 0.48")[1])
exits("runtime --mah 1000 --load 1m:1 --use 1", 0)
exits("runtime --mah 1000 --load 1m:1 --use 1.05", 2)
exits("idle --mah 1000 --ua 40 --need 1000", 0)
exits("idle --mah 1000 --ua 40 --need 1100", 1)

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

code_text = open(os.path.join(ROOT, "scripts", "bat_calc.py"), encoding="utf-8").read()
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
