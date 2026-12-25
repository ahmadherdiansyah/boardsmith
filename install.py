#!/usr/bin/env python3
"""Install or update the boardsmith skills. Python 3.11+, standard library only.

    install.py                   add new skills, update the ones this script installed and nobody edited
    install.py --check           only say what would happen
    install.py --replace NAME    also replace NAME although it is different; the old copy is kept in skills-backup

A skill you edited, or got from somewhere else under the same name, is left alone and named in the output.
Exit 0 = everything is current, 1 = something is not, 2 = could not run as asked.
"""
import argparse, hashlib, json, os, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
JUNK = ("__pycache__", ".DS_Store")


def content(folder):
    """{relative path: hash} of a skill; None when it is not there."""
    if not os.path.isdir(folder):
        return None
    out = {}
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in JUNK]
        for f in files:
            if f not in JUNK:
                path = os.path.join(base, f)
                with open(path, "rb") as fh:
                    out[os.path.relpath(path, folder).replace(os.sep, "/")] = hashlib.sha256(fh.read()).hexdigest()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--replace", action="append", default=[], metavar="NAME")
    ap.add_argument("--from", dest="src", default=os.path.join(HERE, "skills"), help=argparse.SUPPRESS)
    ap.add_argument("--to", dest="dst", default=os.path.expanduser("~/.claude/skills"), help=argparse.SUPPRESS)
    a = ap.parse_args()
    names = sorted(n for n in os.listdir(a.src) if os.path.isfile(os.path.join(a.src, n, "SKILL.md")))
    for n in a.replace:
        if n not in names:
            print(f"error: no skill named {n}; there are: {', '.join(names)}", file=sys.stderr)
            return 2
    note = os.path.join(a.dst, ".boardsmith.json")  # what this script installed, to tell an old copy from an edited one
    try:
        with open(note, encoding="utf-8") as f:
            ours = json.load(f)
    except FileNotFoundError:
        ours = {}
    except (OSError, ValueError) as e:
        print(f"error: cannot read {note}: {e}", file=sys.stderr)
        return 2
    backup, left, todo = os.path.join(os.path.dirname(os.path.abspath(a.dst)), "skills-backup", time.strftime("%Y%m%d-%H%M%S")), 0, 0
    for n in names:
        src, dst = os.path.join(a.src, n), os.path.join(a.dst, n)
        new, now = content(src), content(dst)
        if os.path.islink(dst) or (now is None and os.path.lexists(dst)):
            print(f"  {n}: left alone, {dst} is a link or a file")
            left += 1
            continue
        if now == new:
            ours[n] = new
            continue
        if now is not None and now != ours.get(n) and n not in a.replace:
            print(f"  {n}: left alone, yours is different. To take this version: --replace {n}")
            left += 1
            continue
        todo += 1
        print(f"  {n}: " + ("would be " if a.check else "") + ("installed" if now is None else "updated"))
        if a.check:
            continue
        os.makedirs(a.dst, exist_ok=True)
        fresh = dst + ".new"
        shutil.rmtree(fresh, ignore_errors=True)
        shutil.copytree(src, fresh, ignore=shutil.ignore_patterns(*JUNK))
        if now is not None:
            if now != ours.get(n):
                os.makedirs(backup, exist_ok=True)
                shutil.move(dst, os.path.join(backup, n))
                print(f"      your copy is in {os.path.join(backup, n)}")
            else:
                shutil.rmtree(dst)
        os.rename(fresh, dst)
        ours[n] = new
    if not a.check:
        os.makedirs(a.dst, exist_ok=True)
        with open(note, "w", encoding="utf-8") as f:
            json.dump(ours, f, indent=1)
    print(f"{len(names)} skills: {todo} " + ("to do" if a.check else "installed or updated") + f", {left} left alone, {len(names) - todo - left} already current")
    if todo and not a.check:
        print("Start a new Claude Code session to use them.")
        print("Check this computer: python3 " + os.path.join(a.dst, "pcb-from-scratch", "scripts", "doctor.py"))
    return 1 if left or (a.check and todo) else 0


if __name__ == "__main__":
    sys.exit(main())
