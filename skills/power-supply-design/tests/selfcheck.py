#!/usr/bin/env python3
"""Self-check of pwr_calc.py. Exit 0 = pass. Standard library only.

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
import pwr_calc as c  # noqa: E402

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
d = c.cin(16, 1.2, 6, 600e3, 0.24, 0.87)[0]
close("SLYT670 p2 duty cycle at 16 V", d["duty"], 0.086, 0.01)
d = c.cin(12 * 0.95, 1.2, 6, 600e3, 0.24, 0.87)[0]
close("SLYT670 p2 duty cycle at 11.4 V", d["duty"], 0.121)
close("SLYT670 p2 input capacitor", d["farad"], 4.43e-6)
close("SLYT670 p2 RMS current", d["rms"], 1.97)
close("SLTA055 p6 bulk capacitor", c.bulk(2.774, 560e-9, 0.1)[0]["farad"], 521e-6, 0.002)
# SNVA489C p7 and p9: Cfa agrees; its two Cfb values do not follow from its own equation 5
close("SNVA489 p7 Cfa", c.emi(800e3, 20e-6, 1e-6, 40)[0]["cfa"], 4.9e-6)
close("SNVA489 p9 Cfa", c.emi(370e3, 11e-6, 3.9e-6, 40)[0]["cfa"], 8.3e-6)
close("SNVA489 p6 eq 5, not the printed 2.5 uF", c.emi(800e3, 20e-6, 1e-6, 40)[0]["cfb"], 3.96e-6)
close("SNVA489 p5 eq 2", c.emi(800e3, 20e-6, 1e-6, ripple=0.01, limit=40)[0]["att_db"], 40, 1e-9)
d = c.invert(12, 3.3, 2.5e6, 2.2e-6, 1.3)[0]
close("SLVAFC5 p5 duty cycle", d["duty"], 0.254)
close("SLVAFC5 p5 coil ripple", d["ripple"], 0.554)
close("SLVAFC5 p5 output current", d["iout_max"], 0.763)
# ------------------------------------------------------------ the formulas, worked by hand
d = c.buck(12, 3.3, 2, 500e3, l=10e-6, cout=22e-6, esr=0.005, ilim=3, step=1)[0]
duty = 3.3 / 10.8
close("buck ripple", d["ripple"], 8.7 * duty / 5, 1e-6)
close("buck output current", d["iout_max"], 3 - d["ripple"] / 2, 1e-6)
close("buck output ripple", d["ripple_v"], d["ripple"] / (8 * 500e3 * 22e-6) + 0.005 * d["ripple"], 1e-6)
close("buck overshoot", d["overshoot"], 10e-6 / (2 * 3.3 * 22e-6), 1e-6)
close("buck: the suggested coil gives about the ripple asked for", c.buck(12, 3.3, 2, 500e3, eff=1)[0]["ripple"], 0.6, 1e-6)
close("boost: duty and peak", c.boost(3, 5, 0.5, 1e6, l=4.7e-6)[0]["peak"], 0.5 / 0.48 + 3 * 0.52 / 4.7 / 2, 1e-6)
close("ldo junction", c.ldo(5, 3.3, 0.3, 60)[0]["tj"], 25 + (5.25 - 3.234) * 0.3 * 60, 1e-6)
close("divider", c.divider(3.3, 0.8, 100e-9, 10e3)[0]["r1"], 31250, 1e-6)
# the stability rule against a simulation of the same circuit


def grows(vin, watt, l, cap, r):
    """Coil and capacitor into a load of constant power, kicked by 1 %. Does the swing grow?"""
    v0 = vin / 2 + math.sqrt(vin * vin / 4 - watt * r)
    v, i, dt = v0 * 1.01, watt / v0, math.sqrt(l * cap) / 400
    peaks, best = [], 0.0
    for step in range(400 * 60):
        i += dt * (vin - r * i - v) / l
        v += dt * (i - watt / v) / cap
        best = max(best, abs(v - v0))
        if step % 4000 == 3999:
            peaks.append(best)
            best = 0.0
        if v < v0 / 2:
            return True
    return peaks[-1] > peaks[1]


for r in (0.03, 0.05, 0.07, 0.12):
    v0 = 4.5 + math.sqrt(20.25 - 10 * r)
    says = bool(c.stable(v0, 10, 4.7e-6, 10e-6, r)[2])
    true("stable: simulation agrees at %.2f ohm" % r, says == grows(9, 10, 4.7e-6, 10e-6, r))


def peak(vin, l, cap, r):
    v = i = top = 0.0
    dt = math.sqrt(l * cap) / 20000
    for _ in range(100000):
        i += dt * (vin - r * i - v) / l
        v += dt * i / cap
        top = max(top, v)
    return top


for r in (0.05, 0.2, 0.4):
    close("hotplug: simulation agrees at %.2f ohm" % r, c.hotplug(12, 1e-6, 10e-6, r)[0]["peak"], peak(12, 1e-6, 10e-6, r), 0.003)
true("hotplug: no overshoot above the critical resistance", c.hotplug(12, 1e-6, 10e-6, 0.7)[0]["peak"] == 12 >= peak(12, 1e-6, 10e-6, 0.7))
# ------------------------------------------------------------ limits and nonsense
exits("buck --vin 12 --vout 3.3 --iout 3 --fs 500k --ilim 3", 1)
exits("ldo --vin 12 --vout 3.3 --iout 0.5 --theta 60 --tjmax 125", 1)
exits("ldo --vin 3.4 --vout 3.3 --iout 0.1 --dropout 0.2", 1)
exits("divider --vout 3.3 --vref 0.8 --ifb 100n --r2 200k", 1)
exits("cin --vin 12 --vout 5 --iout 3 --fs 500k --cap 1u", 1)
exits("emi --att 40 --fs 100k --cin 1u --l 1u", 1)
exits("stable --vin 9 --watt 10 --l 4.7u --c 10u --r 0.2", 0)
exits("stable --vin 5 --watt 25 --l 4.7u --c 10u --r 1.5", 1)
exits("hotplug --vin 5 --l 500n --c 10u --r 1 --max 6", 0)
exits("buck --vin nan --vout 3.3 --iout 3 --fs 500k", 2)
exits("buck --vin 12 --vout 3.3 --iout 3 --fs 500x", 2)
refuses("buck cannot step up", c.buck, vin=3, vout=5, iout=1, fs=1e6)
refuses("boost cannot step down", c.boost, vin=5, vout=3, iout=1, fs=1e6)
refuses("ldo cannot step up", c.ldo, vin=3, vout=5, iout=1)
refuses("eff in percent", c.buck, vin=12, vout=5, iout=1, fs=1e6, eff=90)
refuses("zero current", c.cin, vin=12, vout=5, iout=0, fs=1e6)
refuses("emi without a target", c.emi, fs=1e6, cin=1e-5, l=1e-6)
refuses("bulk with half a converter", c.bulk, step=1, l=1e-6, dv=0.1, vin=12)
# ------------------------------------------------------------ every remaining number, worked by hand
d = c.boost(3, 5, 0.5, 1e6, l=4.7e-6, cout=10e-6, esr=0.01, ilim=2)[0]
close("boost duty", d["duty"], 0.52, 1e-9)
close("boost coil range", d["l_min"], 3 * 2 / (0.4 * 0.5 * 5 / 3 * 1e6 * 5), 1e-9)
close("boost coil range, other end", d["l_max"], 2 * d["l_min"], 1e-9)
close("boost ripple current", d["ripple"], 0.331915, 1e-5)
close("boost output current", d["iout_max"], (2 - 0.1659574) * 0.48, 1e-6)
close("boost output ripple", d["ripple_v"], 0.026 + 0.01 * (0.5 / 0.48 + 0.1659574), 1e-6)
close("boost default coil", c.boost(3, 5, 0.5, 1e6)[0]["l"], 4.8e-6, 1e-9)
close("boost output capacitor", c.boost(3, 5, 0.5, 1e6, dv=0.05)[0]["cout_min"], 5.2e-6, 1e-9)
d = c.buck(12, 3.3, 2, 500e3, l=10e-6, dv=0.01)[0]
close("buck output capacitor", d["cout_min"], d["ripple"] / (8 * 500e3 * 0.01), 1e-9)
close("buck peak", d["peak"], 2 + d["ripple"] / 2, 1e-9)
close("buck coil range", d["l_min"], 3.3 * 8.7 / (0.8 * 500e3 * 12), 1e-9)
close("buck coil range, other end", d["l_max"], 2 * d["l_min"], 1e-9)
true("buck says when the coil runs empty", "never reaches zero" in cli("buck --vin 12 --vout 3.3 --iout 0.26 --fs 500k --l 10u")[1])
true("buck does not say it at full load", "never reaches zero" not in cli("buck --vin 12 --vout 3.3 --iout 0.27 --fs 500k --l 10u")[1])
d = c.cin(12, 5, 3, 500e3, l=4.7e-6, eff=1)[0]
r = (1 - 5 / 12) * 5 / (4.7e-6 * 500e3 * 3)
close("cin RMS with a real coil", d["rms"], 3 * math.sqrt(5 / 12 * (7 / 12 + r * r / 12)), 1e-9)
close("cin default ripple and efficiency", c.cin(12, 3.3, 2, 500e3)[0]["farad"], 0.305556 * 0.694444 * 2 / (0.075 * 500e3), 1e-5)
close("bulk with a converter", c.bulk(3, 50e-9, 0.1, 12, 3.3)[0]["input_step"], 3 * 3.3 / 10.8, 1e-9)
d = c.emi(800e3, 20e-6, 1e-6, 40)[0]
close("emi damping capacitor", d["cd"], 80e-6, 1e-9)
close("emi damping resistance", d["esr_d"], 0.223607, 1e-5)
close("stable damping ratio", c.stable(9, 10, 4.7e-6, 10e-6, 0.2)[0]["damping"], (8.1 * 10e-6 * 0.2 - 4.7e-6) / (2 * math.sqrt(4.7e-6 * 10e-6 * 8.1 * 7.9)), 1e-9)
true("ldo efficiency is printed", "66 %" in cli("ldo --vin 5 --vout 3.3 --iout 0.3")[1])
close("ldo headroom", c.ldo(5, 3.3, 0.3, dropout=0.3)[0]["headroom"], 1.4, 1e-9)
close("invert: the chip sees both voltages", c.invert(12, 3.3, 2.5e6, 2.2e-6, 1.3)[0]["chip_volt"], 15.3, 1e-9)
exits("buck --vin 12 --vout 3.3 --iout 2 --fs 500k --cout 1u --dv 30m", 1)
exits("buck --vin 12 --vout 3.3 --iout 2 --fs 500k --cout 100u --dv 30m --step 2 --over 0.2", 0)
exits("buck --vin 12 --vout 3.3 --iout 2 --fs 500k --cout 10u --step 2 --over 0.2", 1)
exits("boost --vin 3 --vout 5 --iout 0.5 --fs 1M --cout 1u --dv 50m", 1)
exits("boost --vin 3 --vout 5 --iout 0.5 --fs 1M --cout 22u --dv 50m", 0)
exits("boost --vin 3 --vout 5 --iout 1 --fs 1M --ilim 2", 1)
exits("boost --vin 3 --vout 5 --iout 1 --fs 1M --cout 1u --esr=-1", 2)
exits("invert --vin 12 --vout 3.3 --fs 2.5M --l 2.2u --ilim 1.3 --iout 1", 1)
exits("invert --vin 1 --vout 12 --fs 2.5M --l 2.2u --ilim 1.3", 2)
close("divider limit", c.divider(3.3, 0.8, 100e-9)[0]["r2_max"], 80e3, 1e-9)
close("ldo heat", c.ldo(5, 3.3, 0.3)[0]["watt"], 0.51, 1e-9)
close("ldo efficiency", c.ldo(5, 3.3, 0.3)[0]["eff"], 0.66, 1e-9)
true("invert prints duty and ripple", "25.4 %, coil ripple 554 mA" in cli("invert --vin 12 --vout 3.3 --fs 2.5M --l 2.2u --ilim 1.3")[1])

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

code_text = open(os.path.join(ROOT, "scripts", "pwr_calc.py"), encoding="utf-8").read()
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
