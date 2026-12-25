#!/usr/bin/env python3
"""Self-check for solve.py. The solver part runs only where KiPI is installed, and says so when it did not run."""
import os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.dont_write_bytecode = True
import solve

fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", detail)


# heat leaves through the thermal pad where there is one, else through all pins
check("QFN: thermal pad", solve.heat_pads([(str(i), .2, True) for i in range(1, 33)] + [("33", 7.3, True)]) == ["33"])
check("SOT-23-5: all pins", solve.heat_pads([(str(i), .7, True) for i in range(1, 6)]) == ["1", "2", "3", "4", "5"])
check("two equal pads", solve.heat_pads([("1", 2., True), ("2", 2., True)]) == ["1", "2"])
check("an unconnected pin carries no heat away", solve.heat_pads([(str(i), .7, i != 4) for i in range(1, 6)]) == ["1", "2", "3", "5"])
check("nothing connected: use what there is", solve.heat_pads([("1", 1., False)]) == ["1"])
pts = solve.grid([(0, 0), (4, 0), (4, 2), (0, 2)], 4)
check("heat is spread over the pad, not put in one point", len(pts) == 16 and min(p[0] for p in pts) == .5 and max(p[1] for p in pts) == 1.75, pts)
check("theta", solve.theta("U2=54.1:125") == ("U2", 54.1, 125.0) and solve.theta("U2=54.1") == ("U2", 54.1, None))
for bad in ("U2", "U2=", "U2=x"):
    try: solve.theta(bad); check("bad theta " + bad, False)
    except ValueError: pass

ran = "solver NOT run: KiPI is not installed here"
if os.path.exists(solve.PYTHON) and os.path.isdir(os.path.join(solve.SRC, "examples")):
    X = os.path.join(solve.SRC, "examples", "validation", "power_chain", "power_chain")
    snap, setup = X + ".kipi.json.gz", X + ".kipi-setup.yml"

    def run(*a):
        r = subprocess.run([sys.executable, os.path.join(HERE, "..", "scripts", "solve.py"), *a], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    before = open(setup, "rb").read()
    rc, t = run("dc", snap, setup)
    with tempfile.TemporaryDirectory() as d:
        import json
        out = os.path.join(d, "r.json")
        rc2, _ = run("dc", snap, setup, "--json", out)
        j = json.load(open(out)) if os.path.exists(out) else {}
        check("dc json", rc2 == rc and j.get("schema") == "kipi-result/1" and j.get("mode") == "dc" and j["loads"][0]["name"] and "limit_low" in j["loads"][0] and abs(j["board_date"] - os.path.getmtime(snap)) < 1, str(j)[:300])
        def pictures(j, kinds):
            m = j.get("maps") or []
            files = [os.path.join(d, x["file"]) for x in m]
            return (bool(m) and {x["kind"] for x in m} == kinds and all(x["layer"] and x["group"] for x in m if x["kind"] in ("voltage", "current"))
                    and len(set(files)) == len(files) and all(open(f, "rb").read(4) == b"\x89PNG" for f in files)
                    and j["report"] == "r.kipi-report.html" and "<html" in open(os.path.join(d, j["report"]), encoding="utf-8").read(200))
        out = os.path.join(d, "r.result.json")
        rc3, t3 = run("dc", snap, setup, "--json", out, "--report")
        j = json.load(open(out)) if os.path.exists(out) else {}
        check("dc report and maps", rc3 == rc and pictures(j, {"voltage", "current"}), t3[-300:] + str(j.get("maps"))[:300])
        rc3, t3 = run("dc", snap, setup, "--report")
        check("--report without --json is refused", rc3 == 2 and "--json" in t3, t3[-200:])
        run("heat", snap, setup, "--ambient", "40", "--json", out, "--report")
        j = json.load(open(out)) if os.path.exists(out) else {}
        check("heat maps only, old maps gone", pictures(j, {"temperature"}) and len(os.listdir(os.path.join(d, "r-maps"))) == len(j["maps"]), str(j.get("maps"))[:300])
        check("heat json", j.get("mode") == "heat" and j.get("ambient_c") == 40 and isinstance(j.get("parts"), list) and j.get("peak_c", 0) >= 40, str(j)[:300])
    check("dc", rc in (0, 1) and "load" in t and "via" in t and "Traceback" not in t, t[-600:])
    rc, t = run("heat", snap, setup, "--ambient", "40")
    check("heat", rc in (0, 1) and "hottest" in t and "Traceback" not in t, t[-600:])
    with tempfile.TemporaryDirectory() as d:
        import shutil
        own = shutil.copy(setup, d)
        rc, t = run("stackup", snap, own, "--mm", ".035,1.5,.035", "--er", "4.5")
        check("laminate must be named: it changes the temperature", rc == 2 and "--material" in t, t[-300:])
    Y = os.path.join(solve.SRC, "examples", "validation", "ac_decap", "ac_decap")
    import re
    vrm = re.search(r"vrms:\n- name: (.+)", open(Y + ".kipi-setup.yml").read()).group(1).strip("'\"")
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "r.result.json")
        rc, t = run("ac", Y + ".kipi.json.gz", Y + ".kipi-setup.yml", vrm, "--json", out, "--report")
        j = json.load(open(out)) if os.path.exists(out) else {}
        check("ac report and maps", {"impedance", "probes"} <= {x["kind"] for x in j.get("maps", [])} and os.path.exists(os.path.join(d, j.get("report", "?"))), t[-300:] + str(j.get("maps")))
    check("ac", rc == 0 and "probe" in t and "ohm at" in t, t[-500:])
    rc, t = run("dc", snap, setup, "--set", "no such part=1")
    check("unknown name is refused", rc == 2 and "no such part" in t, t[-300:])
    with tempfile.TemporaryDirectory() as d:
        rc, t = run("snapshot", snap, os.path.join(d, "o.kipi.json.gz"), "--expect-layers", "9")
        check("lost inner layers are caught", rc == 1 and "9" in t, t[-300:])
    check("input setup is left alone", open(setup, "rb").read() == before)
    ran = "solver run on KiPI's power_chain example"
print(("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}") + "; " + ran)
sys.exit(bool(fails))
