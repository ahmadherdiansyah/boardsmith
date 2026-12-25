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
print("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}")
sys.exit(bool(fails))
