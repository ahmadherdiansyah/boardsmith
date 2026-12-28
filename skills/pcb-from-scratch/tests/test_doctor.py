#!/usr/bin/env python3
"""Self-check for doctor.py, on made-up installations. Exit 0 = pass."""
import json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.dont_write_bytecode = True
import doctor

fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", str(detail)[:500])


def put(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


ALL = {k: (True, "") for k in doctor.PROBES}
without = lambda *names: ALL | {n: (False, "not found") for n in names}
state = lambda skill, have, there=frozenset(doctor.NEEDS): doctor.judge(skill, have, there)[0]
check("everything there", all(state(s, ALL) == "ready" for s in doctor.NEEDS))
check("one CAD program is enough to start a board", state("pcb-from-scratch", without("easyeda")) == "ready" and state("pcb-from-scratch", without("kicad")) == "ready")
check("no CAD program at all", state("pcb-from-scratch", without("kicad", "easyeda")) == "no")
check("kipi without KiPI", state("kipi", without("kipi")) == "no")
check("pcb-judge still reads EasyEDA files without KiCad", state("pcb-judge", without("kicad")) == "partly")
check("a skill that needs another skill", state("pcb-dashboard", ALL, {"pcb-dashboard"}) == "no" and "pcb-from-scratch" in str(doctor.judge("pcb-dashboard", ALL, {"pcb-dashboard"})))
check("what is missing is named with a way to fix it", all(doctor.PROBES[p][1] and doctor.PROBES[p][2] for p in doctor.PROBES))
check("every need is a known probe or skill", all(x in doctor.PROBES or x in doctor.NEEDS for must, nice in doctor.NEEDS.values() for g in [*must, *[n[0] for n in nice]] for x in ([g] if isinstance(g, str) else g)))
repo = os.path.join(HERE, "..", "..")
if os.path.exists(os.path.join(repo, "..", "install.py")):
    names = {n for n in os.listdir(repo) if os.path.exists(os.path.join(repo, n, "SKILL.md"))}
    check("every skill of the repo is covered", names == set(doctor.NEEDS), names ^ set(doctor.NEEDS))

with tempfile.TemporaryDirectory() as home:
    skills = os.path.join(home, ".claude", "skills")
    for n in doctor.NEEDS:
        put(os.path.join(skills, n, "SKILL.md"))
    put(os.path.join(skills, "kipi", "scripts", "solve.py"), "v1")
    sha = doctor.digest(os.path.join(skills, "kipi", "scripts", "solve.py"))
    put(os.path.join(skills, ".boardsmith.json"), json.dumps({"kipi": {"scripts/solve.py": sha, "scripts/gone.py": sha}}))
    put(os.path.join(home, ".claude.json"), json.dumps({"mcpServers": {"kicad": {"command": "definitely-not-here", "env": {"TOKEN": "SECRET123"}}}}))
    env = {"HOME": home, "PATH": "/usr/bin:/bin", "KIPI_SRC": home + "/none", "KIPI_PYTHON": home + "/none"}

    def run(*a):
        r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "..", "scripts", "doctor.py"), *a], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout + r.stderr
    rc, out = run()
    check("a skill with a lost file is not ready", rc == 1 and "scripts/gone.py" in out, out)
    check("KiPI missing is said, with the fix", "KIPI_SRC" in out, out)
    check("settings are never printed", "SECRET123" not in out and "TOKEN" not in out, out)
    check("broken connector is seen", "definitely-not-here" in out, out)
    rc, out = run("--json")
    j = json.loads(out)
    check("json", rc == 1 and {s["name"] for s in j["skills"]} == set(doctor.NEEDS) and next(s for s in j["skills"] if s["name"] == "kipi")["state"] == "no", out)
    put(os.path.join(home, ".claude.json"), "{}")
    put(os.path.join(home, ".codex", "config.toml"), '[mcp_servers.kicad]\ncommand = "/bin/sh"\nenv = { TOKEN = "SECRET123" }\n')
    j = {p["id"]: p for p in json.loads(run("--json")[1])["programs"]}
    check("a connector registered in Codex is found and named", j["connector"]["found"] and "Codex" in j["connector"]["detail"], j["connector"])
    put(os.path.join(home, ".codex", "config.toml"), "")
    put(os.path.join(home, ".config", "opencode", "opencode.json"), json.dumps({"mcp": {"kicad": {"command": ["/bin/sh", "x"]}}}))
    j = {p["id"]: p for p in json.loads(run("--json")[1])["programs"]}
    check("a connector in OpenCode, command as a list", j["connector"]["found"] and "OpenCode" in j["connector"]["detail"], j["connector"])
    os.remove(os.path.join(home, ".config", "opencode", "opencode.json"))
    conn = lambda: next(p for p in json.loads(run("--json")[1])["programs"] if p["id"] == "connector")
    put(os.path.join(home, ".config", "opencode", "opencode.jsonc"), '{\n // a note, "quoted"\n "url": "http://x", /* more */\n "mcp": {"kicad": {"command": ["/bin/sh"],},}\n}')
    c = conn(); check("OpenCode settings with comments", c["found"] and "OpenCode" in c["detail"], c)
    put(os.path.join(home, ".config", "opencode", "opencode.jsonc"), '{"mcp": {"kicad": {"command": ["/bin/sh"], "enabled": false}}}')
    c = conn(); check("switched off in OpenCode is not ready", not c["found"] and "switched off" in c["detail"], c)
    put(os.path.join(home, ".config", "opencode", "opencode.jsonc"), "{}")
    put(os.path.join(home, ".codex", "config.toml"), '[mcp_servers.kicad]\ncommand = "/bin/sh"\nenabled = false\n')
    c = conn(); check("switched off in Codex is not ready", not c["found"] and "switched off" in c["detail"], c)
    put(os.path.join(home, ".codex", "config.toml"), "")
    put(os.path.join(home, ".claude.json"), json.dumps({"projects": {"/work/a": {"mcpServers": {"kicad": {"command": "/bin/sh"}}}}}))
    c = conn(); check("registered for one project only is said", c["found"] and "/work/a" in c["detail"], c)
    put(os.path.join(home, ".claude.json"), "{}")
    tools = os.path.join(home, "tools")
    for x in ("pdftotext", "pdfinfo"):
        put(os.path.join(tools, x)); os.chmod(os.path.join(tools, x), 0o755)
    old, os.environ["PATH"] = os.environ["PATH"], tools
    check("page pictures need pdftoppm", doctor.pdf() == (False, "pdftoppm not found"), doctor.pdf()); os.environ["PATH"] = old
    check("says when other agents cannot see the skills", "0 of 17" in run()[1], run()[1])
    os.makedirs(os.path.join(home, ".agents", "skills")); os.symlink(os.path.join(skills, "kipi"), os.path.join(home, ".agents", "skills", "kipi"))
    check("counts the skills other agents can see", "1 of 17" in run()[1], run()[1])
    put(os.path.join(home, ".claude.json"), "{broken")
    check("broken settings file does not stop it", "Traceback" not in run()[1], run()[1])
    put(os.path.join(skills, "eco-change", "tests", "selfcheck.py"), "import sys; print('boom'); sys.exit(1)")
    put(os.path.join(skills, "mechanical-fit", "tests", "selfcheck.py"), "print('fine')")
    rc, out = run("--test")
    check("--test runs the self-checks", rc == 1 and "boom" in out and "mechanical-fit" in out, out)
print("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}")
sys.exit(bool(fails))
