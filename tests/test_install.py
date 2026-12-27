#!/usr/bin/env python3
"""Self-check for install.py, in a temporary folder. Exit 0 = pass."""
import os, subprocess, sys, tempfile
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", str(detail)[:600])


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def read(path):
    return open(path).read() if os.path.exists(path) else None


with tempfile.TemporaryDirectory() as t:
    src, dst = os.path.join(t, "repo", "skills"), os.path.join(t, "home", "skills")
    S, D = lambda *p: os.path.join(src, *p), lambda *p: os.path.join(dst, *p)

    def run(*a):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "install.py"), "--from", src, "--to", dst, *a], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    for n in ("one", "two"):
        put(S(n, "SKILL.md"), n + " v1"); put(S(n, "scripts/old.py"), "old"); put(S(n, "scripts/__pycache__/x.pyc"), "junk")
    put(D("mine", "SKILL.md"), "private"); put(D("two", "SKILL.md"), "two, my own"); put(D("two", "notes.md"), "private notes")
    rc, out = run("--check")
    check("--check writes nothing", rc == 1 and not os.path.exists(D("one")), out)
    rc, out = run()
    check("installs what is missing", read(D("one", "SKILL.md")) == "one v1" and not os.path.exists(D("one", "scripts/__pycache__")), out)
    check("leaves a different skill alone, and says so", rc == 1 and read(D("two", "SKILL.md")) == "two, my own" and "two" in out and "--replace two" in out, out)
    put(S("one", "SKILL.md"), "one v2"); os.remove(S("one", "scripts/old.py"))
    rc, out = run()
    check("updates its own unchanged copy, removes old files", read(D("one", "SKILL.md")) == "one v2" and read(D("one", "scripts/old.py")) is None, out)
    put(D("one", "SKILL.md"), "one v2, edited by me"); put(S("one", "SKILL.md"), "one v3")
    rc, out = run()
    check("an edited copy is kept", rc == 1 and read(D("one", "SKILL.md")) == "one v2, edited by me", out)
    put(D("one", "SKILL.md"), "one v2"); put(D("one", "extra.md"), "mine")
    rc, out = run()
    check("a file added by the user is kept", rc == 1 and read(D("one", "extra.md")) == "mine", out)
    rc, out = run("--replace", "two", "--replace", "one")
    saved = [os.path.join(b, f) for b, _, fs in os.walk(os.path.join(t, "home")) for f in fs if "backup" in b]
    check("--replace updates and keeps a backup outside skills", rc == 0 and read(D("two", "SKILL.md")) == "two v1" and any(read(f) == "private notes" for f in saved)
          and not any(f.startswith(dst + os.sep) for f in saved), (out, saved))
    check("other skills untouched", read(D("mine", "SKILL.md")) == "private")
    check("second run has nothing to do", run()[0] == 0 and run("--check")[0] == 0)
    check("unknown name refused", run("--replace", "nope")[0] == 2)
    os.symlink(S("two"), D("three")); put(S("three", "SKILL.md"), "three")
    rc, out = run("--replace", "three")
    check("a linked skill is not written through", rc != 0 and os.path.islink(D("three")) and read(S("two", "SKILL.md")) == "two v1", out)
with tempfile.TemporaryDirectory() as t:
    src, dst, shared, other = (os.path.join(t, *p) for p in (("repo", "skills"), (".claude", "skills"), (".agents", "skills"), (".cline", "skills")))

    def run(*a, to=dst, agents=shared):
        r = subprocess.run([sys.executable, os.path.join(ROOT, "install.py"), "--from", src, "--to", to, "--agents", agents, *a], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr
    for n in ("one", "two", "three"):
        put(os.path.join(src, n, "SKILL.md"), n + " v1")
    put(os.path.join(shared, "two", "SKILL.md"), "somebody else's two"); put(os.path.join(dst, "three", "SKILL.md"), "my three")
    rc, out = run("--check")
    check("--check makes no link", not os.path.lexists(os.path.join(shared, "one")) and "one" in out, out)
    rc, out = run("--claude-only")
    check("--claude-only makes no link", read(os.path.join(dst, "one", "SKILL.md")) == "one v1" and not os.path.lexists(os.path.join(shared, "one")), out)
    rc, out = run()
    check("other agents get a link to the one copy", os.path.islink(os.path.join(shared, "one")) and read(os.path.join(shared, "one", "SKILL.md")) == "one v1", out)
    check("a skill of another origin is not replaced by a link", rc == 1 and read(os.path.join(shared, "two", "SKILL.md")) == "somebody else's two" and os.path.join(shared, "two") in out, out)
    check("a skill that is not ours is not shared", not os.path.lexists(os.path.join(shared, "three")), out)
    rc, out = run("--link", other)
    check("--link adds one more folder", read(os.path.join(other, "two", "SKILL.md")) == "two v1", out)
    put(os.path.join(src, "one", "SKILL.md"), "one v2")
    run()
    check("an update reaches every agent", read(os.path.join(shared, "one", "SKILL.md")) == read(os.path.join(other, "one", "SKILL.md")) == "one v2")
    same = os.path.join(t, "same"); os.makedirs(os.path.join(same, "real")); os.symlink(os.path.join(same, "real"), os.path.join(same, "alias"))
    rc, out = run(to=os.path.join(same, "real"), agents=os.path.join(same, "alias"))
    check("one shared folder under two names is fine", rc == 0 and not os.path.islink(os.path.join(same, "real", "one")) and read(os.path.join(same, "real", "one", "SKILL.md")) == "one v2", out)
    clean = os.path.join(t, "clean")
    rc, out = run(to=os.path.join(clean, "c"), agents=os.path.join(clean, "a"))
    check("clean install, then nothing to do", rc == 0 and run("--check", to=os.path.join(clean, "c"), agents=os.path.join(clean, "a"))[0] == 0, out)
with tempfile.TemporaryDirectory() as t:
    env = {**os.environ, "HOME": t, "PATH": "/usr/bin:/bin"}
    cmd = os.path.join(t, ".local", "bin", "boardsmith")

    def go(*a, **k):
        r = subprocess.run([str(x) for x in a], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL, **k)
        return r.returncode, r.stdout + r.stderr
    install = (sys.executable, os.path.join(ROOT, "install.py"))
    rc, out = go(*install)
    check("the real skills install with the command, and PATH is explained", rc == 0 and os.path.islink(cmd) and "PATH" in out, out)
    check("nothing to do afterwards", go(*install, "--check")[0] == 0)
    call = lambda *a, **k: go(sys.executable, cmd, *a, **k)
    check("the command can be run directly", os.access(cmd, os.X_OK))
    rc, out = call()
    check("without arguments it lists its commands", rc == 0 and all(w in out for w in ("doctor", "dashboard", "status", "datasheet")), out)
    check("unknown command", call("nope")[0] == 2)
    check("doctor", "ready" in call("doctor")[1] and '"skills"' in call("doctor", "--json")[1])
    p = os.path.join(t, "board one"); os.makedirs(p)
    rc, out = call("init", p)
    check("init makes a project", rc == 0 and os.path.exists(os.path.join(p, "design.toml")), out)
    check("status here equals status FOLDER", call("status", cwd=p) == call("status", p), call("status", cwd=p))
    check("options and exit codes pass through", "--port" in call("dashboard", "--help")[1] and call("datasheet", "nope")[0] != 0)
    os.remove(cmd); put(cmd, "somebody else's program")
    rc, out = go(*install)
    check("another program of that name is kept", rc == 1 and read(cmd) == "somebody else's program" and cmd in out, out)
print("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}")
sys.exit(bool(fails))
