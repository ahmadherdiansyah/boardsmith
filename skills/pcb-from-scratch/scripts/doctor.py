#!/usr/bin/env python3
"""Is this computer ready for the boardsmith skills? Looks only; changes and installs nothing. Standard library only.

    doctor.py            programs found, and for each skill: ready, partly, or not ready and why
    doctor.py --test     also run the skills' own self-checks (about two minutes)
    doctor.py --json     the same as JSON

Exit 0 = every installed skill can do its main job, 1 = at least one cannot, 2 = could not run.
"""
import argparse, concurrent.futures, hashlib, json, os, plistlib, re, shutil, subprocess, sys

HOME = os.path.expanduser("~")
SKILLS = os.path.join(HOME, ".claude", "skills")
SHARED = os.path.join(HOME, ".agents", "skills")  # read by Codex, Copilot, Gemini CLI, Cursor, OpenCode, ...
KICAD = "/Applications/KiCad/KiCad.app/Contents"
KPY = KICAD + "/Frameworks/Python.framework/Versions/Current/bin/python3"
EASYEDA = "/Applications/EasyEDA-Pro.app/Contents"
TRIED = {"kicad": "10.", "easyeda": "4.1.", "kipi": "1.0.2"}  # versions the skills were run with


def out(*cmd, timeout=40, **env):
    """(worked, last line it printed)"""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env={**os.environ, **env}, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, type(e).__name__
    lines = [x.strip() for x in (r.stdout if r.returncode == 0 else r.stderr or r.stdout).splitlines() if x.strip()]
    return r.returncode == 0, lines[-1][:160] if lines else ""


def tried(name, version):
    return version if version.startswith(TRIED[name]) else f"{version}; the skills were only tried with {TRIED[name]}{'x' if TRIED[name].endswith('.') else ''}"


def python():
    v = ".".join(map(str, sys.version_info[:3]))
    return sys.version_info >= (3, 11), v


def kicad():
    cli = shutil.which("kicad-cli") or KICAD + "/MacOS/kicad-cli"
    ok, text = out(cli, "version")
    if not ok:
        return False, "kicad-cli not found or does not run"
    ok, why = out(KPY, "-c", "import pcbnew; print(pcbnew.GetBuildVersion())")
    return (True, tried("kicad", text)) if ok else (False, f"kicad-cli {text} works, but KiCad's Python at {KPY} cannot load pcbnew ({why})")


def easyeda():
    if not os.path.exists(EASYEDA + "/MacOS/EasyEDA-Pro"):
        return False, "not in /Applications"
    try:
        with open(EASYEDA + "/Info.plist", "rb") as f:
            v = str(plistlib.load(f).get("CFBundleShortVersionString", "unknown version"))
    except (OSError, ValueError):
        v = "unknown version"
    return True, tried("easyeda", v)


def kipi():
    src = os.path.expanduser(os.environ.get("KIPI_SRC", "~/Downloads/KiPI"))
    py = os.path.expanduser(os.environ.get("KIPI_PYTHON", "~/Library/Application Support/KiPI/venv/bin/python"))
    if not os.path.isdir(os.path.join(src, "kipi")):
        return False, f"KiPI not in {src}"
    if not os.path.exists(py):
        return False, f"KiPI is in {src}, but its Python environment is not at {py}"
    ok, text = out(py, "-B", "-c", "import kipi, kipi.dc.pi.tree, kipi.ac.solver.sweep; print(kipi.__version__)", PYTHONPATH=src)
    return (True, tried("kipi", text)) if ok else (False, "its solver does not load: " + text)


def plain(text):
    """JSON from JSON with comments and trailing commas; strings are left as they are."""
    keep = lambda m: m[0] if m[0].startswith('"') else ""
    text = re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', keep, text, flags=re.S)
    return re.sub(r'"(?:\\.|[^"\\])*"|,(?=\s*[}\]])', keep, text)


def servers():
    """[(where, its command, switched on)] for the server named kicad, [settings files that cannot be read]"""
    found, bad = [], []
    places = [("Claude Code", ".claude.json", "mcpServers"), ("Codex", ".codex/config.toml", "mcp_servers"), ("Copilot", ".copilot/mcp-config.json", "mcpServers"),
              ("Cursor", ".cursor/mcp.json", "mcpServers"), ("Gemini CLI", ".gemini/settings.json", "mcpServers"),
              ("OpenCode", ".config/opencode/opencode.json", "mcp"), ("OpenCode", ".config/opencode/opencode.jsonc", "mcp")]
    for agent, rel, key in places:
        path = os.path.join(HOME, *rel.split("/"))
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if rel.endswith(".toml"):
                import tomllib  # here, so that an older Python can still be told that it is too old
                d = tomllib.loads(text)
            else:
                d = json.loads(plain(text))
            projects = d.get("projects", {}) if agent == "Claude Code" else {}
            for where, s in ((agent, d.get(key)), *((f"{agent} for {k} only", p.get(key)) for k, p in projects.items())):
                if s and "kicad" in s:
                    c = s["kicad"].get("command") or []
                    found.append((where, [str(x) for x in (c if isinstance(c, list) else [c]) + s["kicad"].get("args", [])], s["kicad"].get("enabled", True)))
                    break
        except (OSError, ImportError, ValueError, AttributeError, TypeError) as e:
            bad.append(f"~/{rel} ({type(e).__name__})")
    return found, bad


def connector():
    """Only names and commands are read; settings such as keys are never printed."""
    found, bad = servers()
    if not found:
        return False, "no server named kicad in your agents' settings" + ("; cannot read " + ", ".join(bad) if bad else "")
    good, why = [], []
    for agent, cmd, on in found:
        if not on:
            why.append(f"registered in {agent}, but switched off there")
        elif cmd and not shutil.which(os.path.expanduser(cmd[0])):
            why.append(f"registered in {agent}, but its command {cmd[0]} is not found")
        elif [a for a in cmd[1:] if a.endswith((".js", ".py")) and not os.path.exists(os.path.expanduser(a))]:
            why.append(f"registered in {agent}, but its program file is gone")
        else:
            good.append(agent)
    if good:
        why.insert(0, f"registered in {', '.join(good)}; not started by this check")
    return bool(good), "; ".join(why)


def happy():
    if all(os.path.isfile(os.path.join(SHARED, n, "SKILL.md")) for n in ("lcsc", "jlcpcb")):
        return True, "found in ~/.agents/skills"
    root = os.path.join(HOME, ".claude")
    for base, dirs, _ in os.walk(os.path.join(root, "plugins")):
        if base.count(os.sep) - root.count(os.sep) > 6:
            dirs[:] = []
        elif os.path.basename(base) == "kicad-happy" and os.path.isdir(os.path.join(base, "skills")):
            return True, "found"
    return False, "not found"


def yaml():
    ok, text = out(sys.executable, "-c", "import yaml; print(yaml.__version__)")
    return (True, text) if ok else (False, f"not in {sys.executable}")


def pdf():
    gone = [x for x in ("pdftotext", "pdfinfo", "pdftoppm") if not shutil.which(x)]
    return not gone, ", ".join(gone) + " not found" if gone else "found"


def browser():
    apps = ("Google Chrome", "Chromium", "Microsoft Edge", "Brave Browser")
    hit = next((a for a in apps if os.path.exists(f"/Applications/{a}.app")), None) or next((x for x in ("google-chrome", "chromium") if shutil.which(x)), None)
    return bool(hit), hit or "none found"


# id: (check, name, how to fix)
PROBES = {
    "python": (python, "Python 3.11 or newer", "install a newer Python and make it the python3 on your PATH"),
    "kicad": (kicad, "KiCad", "install KiCad 10 in /Applications from kicad.org"),
    "easyeda": (easyeda, "EasyEDA Pro", "install EasyEDA Pro in /Applications from easyeda.com"),
    "kipi": (kipi, "KiPI", "unpack KiPI, start it once so it builds its environment; other places: set KIPI_SRC and KIPI_PYTHON"),
    "connector": (connector, "KiCad connector (MCP)", "set up KiCAD-MCP-Server and add it to your agent under the name kicad"),
    "happy": (happy, "kicad-happy skills", "install kicad-happy: its lcsc and jlcpcb skills"),
    "yaml": (yaml, "PyYAML", "python3 -m pip install pyyaml"),
    "pdf": (pdf, "PDF text tools", "brew install poppler"),
    "browser": (browser, "Chrome or similar", "install Chrome, Chromium, Edge or Brave"),
}
EITHER = ("kicad", "easyeda")
# skill: (what it cannot do without, [(what helps, what is lost without it)]). A tuple means any one of them.
NEEDS = {
    "pcb-from-scratch": (["python", EITHER], [("part-judge", "checking parts"), ("pcb-judge", "checking the layout"), ("kipi", "checking power on the board")]),
    "pcb-dashboard": (["python", "pcb-from-scratch"], [("pdf", "showing datasheet pages")]),
    "easyeda-pro-cli": (["python", "easyeda"], []),
    "easyeda-wired-schematic": (["python", "easyeda", "easyeda-pro-cli"], []),
    "part-judge": (["python"], [("pdf", "reading a downloaded datasheet")]),
    "datasheet-db": (["python"], [("pdf", "searching inside datasheets")]),
    "stackup-impedance": (["python"], [("yaml", "reading a stackup file")]),
    "thermal-design": (["python"], []),
    "audio-design": (["python"], [("pcb-judge", "measuring the audio tracks on a layout")]),
    "power-supply-design": (["python"], []),
    "rf-design": (["python"], [("pcb-judge", "measuring the RF tracks on a layout")]),
    "battery-design": (["python"], []),
    "emc-esd": (["python"], [("pcb-judge", "return paths and ESD order on a layout")]),
    "sensor-adc": (["python"], []),
    "motor-load-drive": (["python"], [("pcb-judge", "track widths for the motor current")]),
    "schematic-review": (["python"], [("kicad", "reading a .kicad_sch file directly")]),
    "kipi": (["python", "kipi"], [("yaml", "writing and checking a setup file")]),
    "pcb-judge": (["python"], [("kicad", "judging KiCad boards"), ("browser", "the full PDF report")]),
    "mechanical-fit": (["python"], [("yaml", "reading a stack file")]),
    "dft-testability": (["python", "kicad"], []),
    "dfm-report-review": ([], []),
    "hardware-docs": (["python"], [("yaml", "your own list of documents")]),
    "board-bringup": (["python"], [("kicad", "checking test points on the board")]),
    "eco-change": (["python"], []),
}
# Not needed by one skill as a whole: only for KiCad projects of pcb-from-scratch.
KICAD_ONLY = [("connector", "drawing a KiCad board from your agent"), ("happy", "looking up LCSC parts and JLCPCB rules")]


def judge(skill, have, there):
    """(ready | partly | no, [why])"""
    ok = lambda x: x in there if x in NEEDS and x not in PROBES or x == "kipi" and skill != "kipi" else have[x][0]
    label = lambda x: PROBES[x][1] if x in PROBES and not (x == "kipi" and skill != "kipi") else f"the {x} skill"
    must, nice = NEEDS[skill]
    gone = [" or ".join(map(label, g)) for g in ((m,) if isinstance(m, str) else m for m in must) if not any(map(ok, g))]
    if gone:
        return "no", ["needs " + g for g in gone]
    extra = list(nice)
    if skill == "pcb-from-scratch" and have["kicad"][0]:
        extra += KICAD_ONLY
    lost = [f"without {label(x)}: no {what}" for x, what in extra if not ok(x)]
    return ("partly", lost) if lost else ("ready", [])


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def files(folder, skill, note):
    """Files the installer put there that are now lost or edited."""
    lost, edited = [], []
    for rel, sha in (note.get(skill) or {}).items():
        path = os.path.join(folder, skill, *rel.split("/"))
        if not os.path.isfile(path):
            lost.append(rel)
        elif digest(path) != sha:
            edited.append(rel)
    return lost, edited


def selftest(folder, skill):
    t = os.path.join(folder, skill, "tests")
    name = next((n for n in ("selfcheck.py", "run_selfcheck.py") if os.path.exists(os.path.join(t, n))), None)
    if not name:
        return None
    return out(KPY if name.startswith("run") else sys.executable, "-B", os.path.join(t, name), timeout=300)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--test", action="store_true"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        have = dict(zip(PROBES, pool.map(lambda p: p[0](), PROBES.values())))
        there = {n for n in NEEDS if os.path.isfile(os.path.join(SKILLS, n, "SKILL.md"))}
        try:
            with open(os.path.join(SKILLS, ".boardsmith.json"), encoding="utf-8") as f:
                note = json.load(f)
        except (OSError, ValueError):
            note = {}
        rows = []
        for n in NEEDS:
            if n not in there:
                rows.append({"name": n, "state": "no", "why": ["not installed: run install.py"], "note": ""})
                continue
            state, why = judge(n, have, there)
            lost, edited = files(SKILLS, n, note)
            if lost:
                state, why = "no", why + ["files lost: " + ", ".join(lost) + "; run install.py --replace " + n]
            rows.append({"name": n, "state": state, "why": why, "note": f"{len(edited)} file(s) edited since it was installed" if edited else ""})
        if a.test:
            todo = [r for r in rows if r["name"] in there and not (r["name"] == "pcb-judge" and not have["kicad"][0])]
            for r, t in zip(todo, pool.map(lambda r: selftest(SKILLS, r["name"]), todo)):
                r["test"] = None if t is None else "pass" if t[0] else "fail"
                if t and not t[0]:
                    r["state"], r["why"] = "no", r["why"] + ["self-check failed: " + t[1]]
    bad = [r["name"] for r in rows if r["state"] == "no"]
    if a.json:
        print(json.dumps({"programs": [{"id": k, "name": PROBES[k][1], "found": ok, "detail": text, "fix": "" if ok else PROBES[k][2]} for k, (ok, text) in have.items()],
                          "skills": rows}, indent=1))
        return 1 if bad else 0
    print("Programs")
    for k, (ok, text) in have.items():
        print(f"  {'ok     ' if ok else 'missing'}  {PROBES[k][1]}: {text}" + ("" if ok else f"\n           fix: {PROBES[k][2]}"))
    print("\nSkills")
    for r in rows:
        tail = {"pass": "  (self-check passed)", None: "  (has no self-check)"}.get(r["test"], "") if "test" in r else ""
        print(f"  {dict(ready='ready    ', partly='partly   ', no='NOT READY')[r['state']]}  {r['name']}{tail}")
        for w in r["why"] + ([r["note"]] if r["note"] else []):
            print(f"               {w}")
    seen = sum(os.path.isfile(os.path.join(SHARED, n, "SKILL.md")) for n in NEEDS)
    print(f"\nOther agents: {seen} of {len(NEEDS)} skills are in ~/.agents/skills" + ("" if seen == len(NEEDS) else "; install.py links them there"))
    count = lambda s: sum(r["state"] == s for r in rows)
    print(f"\n{count('ready')} ready, {count('partly')} partly, {count('no')} not ready."
          + ("" if a.test else " Self-checks not run; add --test."))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
