#!/usr/bin/env python3
"""Keep the record of a from-scratch PCB project honest. Python 3.11+, standard library only.

    pcbflow.py init DIR      create DIR/design.toml from the template (never overwrites)
    pcbflow.py status DIR    current stage; exit 1 past a missing approval or stage 7 check,
                             or when a report is older than the board after stage 7
    pcbflow.py power DIR     rail currents summed back to the source; exit 1 over a limit
    pcbflow.py audit DIR     look for autorouter files; exit 1 if any

Exit 2 = the record cannot be used as written.
"""
import datetime, hashlib, json, os, re, shutil, sys

try:
    import tomllib
except ImportError:
    sys.exit("error: needs Python 3.11 or newer (KiCad's bundled Python is too old; use python3)")

STAGES = {1: "requirements", 2: "architecture", 3: "parts", 4: "schematic", 5: "layout preparation",
          6: "routing", 7: "checks", 8: "release"}
GATED = (2, 4, 5, 7)
ROUTERS = ("user", "claude", "split")
CHECKS = ("pcb_judge", "kipi", "thermal", "mechanical", "test_access")  # stage 7 needs an answer for each


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(2)


def load(folder):
    path = os.path.join(folder, "design.toml")
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except OSError as e:
        die(f"cannot read {path}: {e.strerror}. Start one with: pcbflow.py init {folder}")
    except tomllib.TOMLDecodeError as e:
        die(f"design.toml is not valid TOML: {e}")


def init(folder):
    dst = os.path.join(folder, "design.toml")
    if os.path.exists(dst):
        die(f"{dst} already exists; continue from it instead")
    os.makedirs(folder, exist_ok=True)
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "design.template.toml"), dst)
    print(f"created {dst}")
    return 0


def review(d):
    """What the record says, for `status` and for pcb-dashboard. The only place that decides done, held and next."""
    st, checks = d.get("stage", {}), d.get("check", {})
    done = {n for n in STAGES if st.get(str(n), {}).get("done")}
    approved = {n for n in GATED if st.get(str(n), {}).get("approved")}
    holds, answers = [], []

    def hold(code, text, **more):
        holds.append({"code": code, "text": text, **more})

    for n in sorted(done):
        for earlier in range(1, n):
            if earlier not in done:
                hold("not_done", f"stage {n} is done but stage {earlier} is not done", stage=n, earlier=earlier)
            elif earlier in GATED and earlier not in approved:
                hold("not_approved", f"stage {n} is done but stage {earlier} is not approved", stage=n, earlier=earlier)
    for n in sorted(approved - done):
        hold("approved_early", f"stage {n} is approved but not done", stage=n)
    router = d.get("project", {}).get("router", "")
    if 5 in approved and router not in ROUTERS:
        hold("router", f"router is {router!r}; stage 5 approval must choose one of {', '.join(ROUTERS)}")
    for c in checks:
        if c not in CHECKS:
            hold("check_unknown", f"check {c!r} is not one of {', '.join(CHECKS)}", check=c)
    for c in CHECKS:
        result, skipped = (str(checks.get(c, {}).get(k, "")).strip() for k in ("result", "skipped"))
        answers.append({"name": c, "result": result, "skipped": skipped})
        if result and skipped:
            hold("check_both", f"check {c} has both a result and a skip reason; keep one", check=c)
        elif 7 in done and not result and not skipped:
            hold("check_missing", f"stage 7 is done but check {c} has no result: run it, or write "
                 f"[check.{c}] skipped = why, and tell the user", check=c)
    waiting = [n for n in GATED if n in done and n not in approved]
    todo = [n for n in STAGES if n not in done]
    now = ({"code": "approve", "stage": waiting[0]} if waiting else {"code": "work", "stage": todo[0]} if todo
           else {"code": "held"} if holds else {"code": "finished"})
    stages = [{"n": n, "name": name, "done": str(st.get(str(n), {}).get("done", "")), "gated": n in GATED,
               "approved": str(st.get(str(n), {}).get("approved", ""))} for n, name in STAGES.items()]
    return {"stages": stages, "checks": answers, "holds": holds, "now": now}


BOARDS = (".kicad_pcb", ".eprj3", ".epcb2", ".epro2", ".epro", ".epcb", ".eprj", ".json")
ORDER_FILES = (".zip", ".gbr", ".gtl", ".gbl", ".drl")


def board_files(path):
    """The files that hold the copper. Opening an EasyEDA project rewrites its .eprj3, so that one does not count."""
    if os.path.isdir(path) or path.lower().endswith(".eprj3"):
        pcb = os.path.join(path if os.path.isdir(path) else os.path.dirname(path), "pcb")
        found = sorted(os.path.join(pcb, f) for f in os.listdir(pcb) if f.endswith(".epcb2")) if os.path.isdir(pcb) else []
        return found or [path]
    return [path]


def freshness(folder, d):
    """Which reports and order files are older than the board they speak for.

    {"board": path or None, "changed": time, "reports": how many were found, "stale": [{"path", "kind", "made"}]}
    A KiPI result is as old as the board export it was solved on, not as its own file.
    """
    found, cads, orders = [], [], {}
    for base, dirs, files in os.walk(folder):
        if base != folder and "design.toml" in files:
            dirs[:] = []
            continue
        dirs[:] = sorted(x for x in dirs if not x.startswith(".") and x not in ("node_modules", "__pycache__", "venv"))
        for f in files:
            path, ext = os.path.join(base, f), os.path.splitext(f)[1].lower()
            rel = os.path.relpath(path, folder).replace(os.sep, "/")
            try:
                if f.startswith(".") or os.path.islink(path) or not os.path.isfile(path):
                    continue
                at = os.path.getmtime(path)
                if ext == ".kicad_pcb":
                    cads.append(path)
                elif rel.split("/")[0] in ("release", "fab") and (ext in ORDER_FILES or ext == ".csv" and re.search(r"cpl|pos|pick", f.lower())):
                    top = (rel.split("/")[0], ext == ".csv")  # Gerbers and part positions are made apart, so judged apart
                    orders[top] = max(orders.get(top, (0, "")), (at, rel))
                elif ext == ".json" and os.path.getsize(path) <= 8_000_000:
                    with open(path, encoding="utf-8") as fh:
                        x = json.load(fh)
                    if isinstance(x, dict) and x.get("schema") == "kipi-result/1":
                        found.append(("kipi", rel, made(at, x.get("date"), x.get("board_date")), None))
                    elif isinstance(x, dict) and isinstance(x.get("findings"), list) and "coverage" in x:
                        tool, board = (x.get(k) if isinstance(x.get(k), dict) else {} for k in ("tool", "board"))
                        found.append(("judge", rel, made(at, tool.get("date")), board))
            except (OSError, ValueError, AttributeError, TypeError):
                continue
    judged = max((x for x in found if x[0] == "judge"), key=lambda x: x[2], default=None)
    reports = [x for x in found if x[0] == "kipi"] + ([judged] if judged else [])  # an older judge report is a baseline
    reports += [("order", rel, at, None) for at, rel in orders.values()]
    out = {"board": None, "changed": None, "reports": len(reports), "stale": []}
    named = (d.get("project") or {}).get("board") if isinstance(d.get("project"), dict) else None
    for path in (named, judged and judged[3].get("path"), cads[0] if len(cads) == 1 else None):
        if isinstance(path, str) and path:
            path = os.path.join(folder, os.path.expanduser(path))
            if os.path.isfile(path) and path.lower().endswith(BOARDS) or os.path.isdir(path) and board_files(path) != [path]:
                out["board"] = path
                break
    if not out["board"]:
        return out
    parts = board_files(out["board"])
    changed = max(map(os.path.getmtime, parts))
    if judged and isinstance(judged[3].get("modified"), (int, float)) and judged[3]["modified"] < changed:
        digest = hashlib.sha256()
        for p in parts:
            with open(p, "rb") as f:
                digest.update(f.read())
        if digest.hexdigest() == judged[3].get("sha256"):
            changed = judged[3]["modified"]  # saved again, same content
    out["changed"] = changed
    out["stale"] = [{"path": rel, "kind": kind, "made": at} for kind, rel, at, _ in sorted(reports, key=lambda x: x[1]) if changed > at + 2]
    return out


def made(mtime, date=None, board_date=None):
    """When a report was made: a copy or a git clone changes the file's own time, so the recorded one wins if earlier."""
    times = [mtime]
    try:
        times.append(datetime.datetime.fromisoformat(date).timestamp() + 59)  # recorded to the minute
    except (TypeError, ValueError):
        pass
    if isinstance(board_date, (int, float)):
        times.append(board_date)
    return min(times)


def status(folder):
    d = load(folder)
    r, f = review(d), freshness(folder, d)
    for s in r["stages"]:
        print(f"  {s['n']} {s['name']:<20}{'done' if s['done'] else '-':<6}"
              + ("" if not s["gated"] else "approved" if s["approved"] else "needs approval"))
        if s["n"] == 7:
            for c in r["checks"]:
                if bool(c["result"]) != bool(c["skipped"]):
                    print(f"      {c['name']:<14}" + (c["result"] or "skipped: " + c["skipped"]))
    for h in r["holds"]:
        print("HOLD: " + h["text"])
    for x in f["stale"]:
        print(f"STALE: {x['path']} is older than the board; the board changed after it. Make it again.")
    if f["reports"] and not f["board"]:
        print('NOTE: cannot tell whether the reports fit the board. Set board = "path" under [project].')
    now = r["now"]
    old = bool(f["stale"]) and bool(r["stages"][6]["done"])  # before stage 7 is done, old reports are normal
    name = STAGES.get(now.get("stage"))
    print({"approve": f"now: waiting for approval of stage {now.get('stage')} ({name})",
           "work": f"now: stage {now.get('stage')} ({name})",
           "held": "now: clear the HOLD lines above", "finished": "all stages done" + (", but not for the board as it is now" if old else "")}[now["code"]])
    return 1 if r["holds"] or old else 0


def number(item, key, where):
    v = item.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
        die(f"{where}: {key} must be a number of 0 or more, got {v!r}")
    return float(v)


def power(folder):
    d = load(folder)
    rails = {}
    for r in d.get("rail", []):
        if not r.get("name") or r["name"] in rails:
            die(f"rail name missing or repeated: {r.get('name')!r}")
        rails[r["name"]] = r
    if not rails:
        die("no [[rail]] in design.toml")
    children, own, unverified = {n: [] for n in rails}, dict.fromkeys(rails, 0.0), []
    for n, r in rails.items():
        kind, where = r.get("kind"), f"rail {n}"
        if kind not in ("source", "ldo", "switch", "buck", "boost"):
            die(f"{where}: unknown kind {kind!r}")
        if number(r, "volts", where) == 0:
            die(f"{where}: volts must be above 0")
        if not r.get("source"):
            unverified.append(where)
        if kind == "source":
            continue
        if r.get("from") not in rails:
            die(f"{where}: comes from {r.get('from')!r}, which is not a rail")
        children[r["from"]].append(n)
        if kind in ("buck", "boost") and not 0 < number(r, "efficiency", where) <= 1:
            die(f"{where}: efficiency must be between 0 and 1")
    for n in rails:
        seen, at = set(), n
        while rails[at]["kind"] != "source":
            if at in seen:
                die(f"rail {n} is in a loop: it never reaches a source")
            seen.add(at)
            at = rails[at]["from"]
    for x in d.get("load", []):
        where = f"load {x.get('name')!r}"
        if x.get("rail") not in rails:
            die(f"{where}: rail {x.get('rail')!r} does not exist")
        own[x["rail"]] += number(x, "max_ma", where)
        if not x.get("source"):
            unverified.append(where)

    out, inp, loss, notes = {}, {}, {}, []

    def solve(n):
        r = rails[n]
        for c in children[n]:
            solve(c)
        i = out[n] = own[n] + sum(inp[c] for c in children[n])
        if r["kind"] == "source":
            return
        vin, vout = float(rails[r["from"]]["volts"]), float(r["volts"])
        if r["kind"] in ("ldo", "switch"):
            if r["kind"] == "ldo" and vin <= vout:
                die(f"rail {n}: an LDO cannot make {vout} V from {vin} V")
            if vin - vout < r.get("dropout_v", 0):
                notes.append(f"DROPOUT: {n} has {vin - vout:.2f} V of headroom, needs {r['dropout_v']} V")
            inp[n], loss[n] = i, max(vin - vout, 0) * i
        else:
            if (r["kind"] == "buck") != (vin > vout):
                die(f"rail {n}: a {r['kind']} cannot make {vout} V from {vin} V")
            inp[n] = vout * i / (vin * r["efficiency"])
            loss[n] = vout * i * (1 / r["efficiency"] - 1)

    for n, r in rails.items():
        if r["kind"] == "source":
            solve(n)
    print(f"{'rail':<12}{'V':>6}{'out mA':>10}{'in mA':>10}{'limit mA':>10}{'used':>7}  loss")
    for n, r in rails.items():
        lim = number(r, "limit_ma", f"rail {n}") if "limit_ma" in r else None
        if lim is None:
            notes.append(f"UNVERIFIED: rail {n} has no limit")
        elif out[n] > lim:
            notes.append(f"OVER LIMIT: {n} needs {out[n]:.1f} mA, limit is {lim:.0f} mA")
        print(f"{n:<12}{r['volts']:>6}{out[n]:>10.1f}" + (f"{inp[n]:>10.1f}" if n in inp else f"{'-':>10}")
              + (f"{lim:>10.0f}" if lim is not None else f"{'?':>10}")
              + (f"{out[n] / lim:>7.0%}" if lim else f"{'?':>7}") + (f"  {loss[n]:.0f} mW" if n in loss else "  -"))
    print("Typical-voltage sums of peak loads. Quiescent current and input tolerance are not included.")
    for line in notes + [f"UNVERIFIED: {u} has no source" for u in unverified]:
        print(line)
    return 1 if any(x.startswith(("OVER", "DROPOUT")) for x in notes) else 0


def audit(folder):
    if not os.path.isdir(folder):
        die(f"no such folder: {folder}")
    hits = []
    for base, _, files in os.walk(folder):
        for f in files:
            path, ext = os.path.join(base, f), os.path.splitext(f)[1].lower()
            if ext in (".dsn", ".ses"):
                hits.append(path)
            elif ext == ".rules":
                with open(path, errors="ignore") as fh:
                    if fh.read(200).lstrip().lower().startswith("(rules pcb"):
                        hits.append(path)
    for h in hits:
        print("AUTOROUTER FILE: " + h)
    if not hits:
        print("no autorouter files (this cannot see a router that leaves no file behind)")
    return 1 if hits else 0


if __name__ == "__main__":
    commands = {"init": init, "status": status, "power": power, "audit": audit}
    if len(sys.argv) != 3 or sys.argv[1] not in commands:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(commands[sys.argv[1]](sys.argv[2]))
