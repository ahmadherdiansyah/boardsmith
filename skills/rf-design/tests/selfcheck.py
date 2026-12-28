#!/usr/bin/env python3
"""Self-check of rf_calc.py. Exit 0 = pass. Standard library only.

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
import rf_calc as c  # noqa: E402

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
close("SWRA479 p4: 0 dBm, 1 dB antennas, 100 m, 2445 MHz", c.link(2445, 100)[0]["loss_db"], 80.2, 0.002)
close("P525 eq 6 against eq 5", c.link(1000, 1000)[0]["loss_db"], 32.4 + 60, 0.001)
close("P525 eq 8 against eq 1: e = sqrt(30 p) / d", c.field(30, m=10)[0]["uv_m"], math.sqrt(30) / 10 * 1e6, 0.01)
close("SWRA046 p6: EIRP = E - 95.23 at 3 m", c.field(0)[0]["dbuv_m"], 95.23, 0.001)
d = c.noise(["20:2", "-3:3"])[0]
close("STEER4 amplifier then filter", d["nf_db"], 2.03, 0.003)
d = c.noise(["10:3", "20:6"], bw=10e6)[0]
# the page prints 1.995 + (3.981 - 1) / 10 = 2.393 and 3.79 dB; that sum is 2.293, so 3.60 dB
close("STEER4 two amplifiers, noise factor", d["factor"], 1.995 + 2.981 / 10, 0.001)
close("STEER4 thermal noise in 10 MHz", d["floor_dbm"] - d["nf_db"], -103.86, 0.002)
d = c.intercept(["20:30", "20:40"])[0]
close("STEER7 IP3 in phase", d["oip3_dbm"], 37.6, 0.002)
close("STEER7 IP3 random phase", d["oip3_random_dbm"], 39.6, 0.002)
for n, want in ((3, (1, 2, 1)), (4, (.765369, 1.847759, 1.847759, .765369)), (5, (.6180, 1.6180, 2, 1.6180, .6180))):
    for i, w in enumerate(want):
        close("STEER2 Butterworth n=%d g%d" % (n, i + 1), c.prototype(n)[i], w, 1e-4)
for n, want in ((3, (1.03156, 1.14740, 1.03156)), (5, (1.14681, 1.37121, 1.97500, 1.37121, 1.14681))):
    for i, w in enumerate(want):
        close("STEER2 Chebyshev 0.1 dB n=%d g%d" % (n, i + 1), c.prototype(n, 0.1)[i], w, 1e-4)
d = c.match(100, 1700, 900)[0]
close("STEER64 example 1, Q", d["q"], 4, 1e-6)
close("STEER64 example 1, coil", d["low_pass"]["l_series"], 70.7e-9, 0.002)
close("STEER64 example 1, capacitor", d["low_pass"]["c_shunt"], 0.416e-12, 0.002)
d = c.match(50, 75, 100)[0]
close("STEER64 example 2, series", d["x_series"], 35.35, 0.001)
close("STEER64 example 2, shunt", d["x_shunt"], 106.1, 0.001)
close("SWRA161 p7: VSWR 1.5 is 14 dB", c.mismatch(vswr=1.5)[0]["return_loss_db"], 14, 0.002)
close("SWRA161 p7: VSWR 2 is 9.5 dB", c.mismatch(vswr=2)[0]["return_loss_db"], 9.5, 0.005)
close("SWRA046 p14: dipole at 434 MHz", c.antenna(434)[0]["half_mm"], 346, 0.003)
close("SWRA046 p14: whip at 868 MHz", c.antenna(868)[0]["quarter_mm"], 86.5, 0.003)
# ------------------------------------------------------------ the filter and the match, against a circuit calculation


def ladder(parts, f, rs, rl):
    """Attenuation in dB of a ladder: C to ground, L in series."""
    w = 2 * math.pi * f
    a, b, cc, dd = 1, 0, 0, 1
    for kind, v in parts:
        if kind == "C":
            a, cc = a + b * 1j * w * v, cc + dd * 1j * w * v
        else:
            b, dd = a * 1j * w * v + b, cc * 1j * w * v + dd
    s = 2 * math.sqrt(rs * rl) / (a * rl + b + cc * rs * rl + dd * rs)
    return -20 * math.log10(abs(s))


for n, ripple in ((3, 0), (4, 0), (5, 0.1), (4, 0.5), (6, 0.1), (7, 0.01)):
    d = c.filter_(n, 100, ripple=ripple, at=180)[0]
    close("filter n=%d ripple=%s at 180 MHz" % (n, ripple), ladder(d["parts"], 180e6, 50, d["load"]), d["att_db"], 1e-3)
    d = c.filter_(n, 100, ripple=ripple, at=60)[0]
    true("filter n=%d ripple=%s in the pass band" % (n, ripple), abs(ladder(d["parts"], 60e6, 50, d["load"]) - d["att_db"]) < 1e-3)
for rs, rl in ((50, 200), (300, 50)):
    d = c.match(rs, rl, 433)[0]
    lp = [("L", d["low_pass"]["l_series"]), ("C", d["low_pass"]["c_shunt"])]
    true("match %d to %d ohm passes everything" % (rs, rl), abs(ladder(lp if rl > rs else lp[::-1], 433e6, rs, rl)) < 1e-6)
close("ground: far away it approaches d^2 / (h1 h2)", c.ground(868, 20000, 2, 1.5)[0]["loss_db"], 40 * math.log10(20000) - 20 * math.log10(3), 0.002)
true("ground: near by it swings around free space", abs(c.ground(868, 10, 2, 1.5)[0]["loss_db"] - c.link(868, 10)[0]["loss_db"]) < 20)
# ------------------------------------------------------------ limits and nonsense
exits("link --mhz 868 --m 500 --tx 0 --sens=-90", 1)
exits("link --mhz 868 --m 500 --tx 14 --sens -110", 0)
exits("field --eirp -30 --limit 54", 1)
exits("mismatch --vswr 3", 1)
exits("mismatch --rl 14", 0)
exits("noise --stage=-3:3 --stage 20:1 --need 3", 1)
exits("filter --n 3 --mhz 100 --at 200 --need 40", 1)
exits("noise --stage 20", 2)
exits("noise --stage 20:-1", 2)
exits("mismatch", 2)
exits("mismatch --vswr 2 --rl 9", 2)
refuses("half a filter stage", c.filter_, n=2.5, mhz=100)
refuses("whip too long", c.antenna, mhz=868, mm=200)
refuses("equal resistances", c.match, rs=50, rl=50, mhz=100)
refuses("far field formula close by", c.field, eirp=0, mhz=1, m=3)
refuses("zero distance", c.link, mhz=868, m=0)
# ------------------------------------------------------------ every remaining number, worked by hand
d = c.link(868, 500, 14, -110, 2, 3, 1)[0]
close("link received", d["rx_dbm"], 14 + 2 + 3 - 1 - d["loss_db"], 1e-9)
close("link margin", d["margin_db"], d["rx_dbm"] + 110, 1e-9)
d = c.ground(868, 2000, 2, 1.5, 14, -120, 2, 3)[0]
close("ground received", d["rx_dbm"], 19 - d["loss_db"], 1e-9)
close("ground: free-space loss beside it", d["free_db"], c.link(868, 2000)[0]["loss_db"], 1e-6)
h1, h2, m = 3.0, 1.0, 40.0     # one reflection, worked with complex numbers
k = 2 * math.pi * 433e6 / 299792458
a = sum(s * complex(math.cos(k * x), math.sin(k * x)) / x for s, x in ((1, math.hypot(m, h1 - h2)), (-1, math.hypot(m, h1 + h2))))
close("ground near by", c.ground(433, m, h1, h2)[0]["loss_db"], -20 * math.log10(abs(a) / (2 * k)), 1e-9)
exits("ground --mhz 868 --m 20000 --ht 1 --hr 1 --tx 0 --sens -110", 1)
close("SWRA046 p14: a whip of 1/10 wavelength", c.antenna(299.792458, 100)[0]["r_rad"], 3.95, 1e-6)
close("SWRA046 p14: a whip of 1/5 wavelength", c.antenna(299.792458, 200)[0]["r_rad"], 1220 * 0.2 ** 2.5, 1e-6)
close("SWRA046 p14: just above 1/8", c.antenna(299.792458, 126)[0]["r_rad"], 1220 * 0.126 ** 2.5, 1e-6)
close("SWRA046 p14: just below 1/8", c.antenna(299.792458, 124)[0]["r_rad"], 395 * 0.124 ** 2, 1e-6)
close("SWRA046 p9: mismatch loss at VSWR 2", c.mismatch(vswr=2)[0]["loss_db"], 0.5115, 1e-3)
close("mismatch from a resistance", c.mismatch(ohm=75)[0]["vswr"], 1.5, 1e-9)
close("mismatch from a return loss", c.mismatch(rl=6.0206)[0]["vswr"], 3, 1e-4)
d = c.match(50, 200, 100)[0]["high_pass"]
w = 2 * math.pi * 100e6
close("match high-pass capacitor", d["c_series"], 1 / (w * 50 * math.sqrt(3)), 1e-9)
close("match high-pass coil", d["l_shunt"], 200 / math.sqrt(3) / w, 1e-9)
text = cli("match --rs 50 --rl 200 --mhz 100")[1]
true("match prints the calculated parts: " + text, "138 nH in series, 13.8 pF" in text and "18.4 pF in series, 184 nH" in text)
true("match names the right side", "at the load" in text and "at the source" in cli("match --rs 200 --rl 50 --mhz 100")[1])
text = cli("filter --n 4 --mhz 100 --ripple 0.1")[1]
true("filter numbers its parts and warns about the load", "C1 " in text and "L4 " in text and "load 36.9 ohm" in text)
true("filter with an odd order ends in 50 ohm", "load" not in cli("filter --n 5 --mhz 100 --ripple 0.1")[1].split("STEER2")[0])
close("filter: pass band ripple", c.filter_(5, 100, ripple=0.1, at=100)[0]["att_db"], 0.1, 1e-6)
true("noise prints the floor", "-111.0 dBm" in cli("noise --stage 20:0 --bw 2M")[1])
exits("field --eirp 0 --mhz 10 --m 3", 2)
exits("field --eirp -60 --mhz 30 --m 3", 0)
close("a negative value after a space, on every Python", json.loads(cli("noise --stage 20:2 --stage -3:3 --json")[1])["nf_db"], 2.03, 0.003)
exits("field --eirp -.5 --limit 100", 0)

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

code_text = open(os.path.join(ROOT, "scripts", "rf_calc.py"), encoding="utf-8").read()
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
