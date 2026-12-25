#!/usr/bin/env python3
"""Self-check for dashboard.py: reading projects and serving them. Needs no CAD tool. Exit 0 = pass."""
import http.client, json, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
sys.dont_write_bytecode = True
import dashboard as d

fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", str(detail)[:400])


def put(root, path, text=""):
    p = os.path.join(root, path); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(text)
    return p


TOML = '''[project]
name = "<b>Demo</b>"
[stage.1]
done = "2026-01-01"
[[load]]
name = "MCU"
rail = "3V3"
max_ma = 10
source = ""
[[decision]]
date = "2026-01-01"
what = "x"
'''
JUDGE = {"tool": "pcb-judge", "counts": {"high": 1}, "coverage": [{"area": "RF", "judged": False, "detail": "no net"}],
         "findings": [{"rule": "R1", "severity": "high", "title": "t", "at": [1.0, -2.0]},
                      {"rule": "M3", "severity": "info", "title": "u", "at": [None, None]}], "drc": None}
KIPI = {"schema": "kipi-result/1", "mode": "dc", "loads": [{"name": "U1", "volts": 3.2, "verdict": "PASS"}], "report": "usb.kipi-report.html",
        "maps": [{"file": "usb-maps/01.png", "title": "F.Cu: voltage", "kind": "voltage", "group": "3V3", "layer": "F.Cu"}, {"file": "../../secret.txt", "title": "x", "kind": "voltage"}, 7]}

with tempfile.TemporaryDirectory() as top:
    top = os.path.realpath(top)
    a, broken, bare = (os.path.join(top, n) for n in ("a", "broken", "bare"))
    put(a, "design.toml", TOML)
    put(a, "old/design.toml", TOML); put(a, "old/note.md", "old")
    put(a, "analysis/judge.json", json.dumps(JUDGE)); put(a, "analysis/judge.svg", '<svg viewBox="-3 -79.5 82 82"></svg>')
    put(a, "analysis/usb.json", json.dumps(KIPI)); put(a, "analysis/other.json", "[1]")
    put(a, "analysis/usb.kipi-report.html", "<script>1</script>"); put(a, "analysis/usb-maps/01.png", "png")
    put(a, "docs/pic.png", "png"); put(a, "docs/page.html", "<script>1</script>"); put(a, ".env", "SECRET"); put(a, "docs/.hid", "x")
    put(a, "docs/a b#ü.md", "unicode")
    secret = put(top, "secret.txt", "SECRET"); os.symlink(secret, os.path.join(a, "docs/link.txt"))
    put(broken, "design.toml", "[[rail\n"); put(bare, "design.toml", "[project]\nname = 5\n[stage]\n1 = 3\n")
    put(broken, "analysis/judge.json", "{cut off")

    found = d.find_projects([top])
    check("projects found, backup copies left out", sorted(map(os.path.basename, found)) == ["a", "bare", "broken"], found)
    check("a project folder itself", d.find_projects([a]) == [a])
    p = d.read_project(a)
    names = [f["path"] for f in p["files"]]
    check("stages from pcbflow", p["review"]["now"] == {"code": "work", "stage": 2}, p["review"])
    check("judge", p["judge"]["findings"][0]["at"] == [1, -2] and p["judge"]["view"] == [-3, -79.5, 82, 82] and p["judge"]["svg"] == "analysis/judge.svg", p["judge"])
    check("place unknown is None", p["judge"]["findings"][1]["at"] is None)
    check("kipi", [k["path"] for k in p["kipi"]] == ["analysis/usb.json"], p["kipi"])
    k = p["kipi"][0]
    check("kipi maps: only files of this project", [m["path"] for m in k["maps"]] == ["analysis/usb-maps/01.png"] and k["report"] == "analysis/usb.kipi-report.html", k)
    check("unverified numbers", p["unverified"] == ["load MCU"], p["unverified"])
    check("hidden files, links out and old copies stay out", not any(x in n for n in names for x in (".env", ".hid", "link", "old/")), names)
    b = d.read_project(broken)
    check("broken record is an error, not a pass", b["review"] is None and len(b["errors"]) == 2 and b["judge"] is None, b)
    c = d.read_project(bare)
    check("odd values do not crash the page", c["errors"] or c["review"], c)
    v = d.version(a); check("same files, same version", v == d.version(a))
    time.sleep(.02); put(a, "docs/new.md", "x"); check("change is seen", v != d.version(a))

    old = time.time() - 5000
    board = put(top, "cad/x.kicad_pcb", "copper"); os.utime(board, (old, old)); put(a, "design.toml", TOML.replace("[stage.1]", f'board = "{board}"\n[stage.1]'))
    check("board outside: reports are newer", d.read_project(a)["fresh"] | {"changed": 0} == {"board": board, "changed": 0, "reports": 2, "stale": []}, d.read_project(a)["fresh"])
    v = d.version(a); put(top, "cad/x.kicad_pcb", "new copper"); os.utime(board, (time.time() + 60,) * 2)
    check("a changed board outside the project refreshes the page", v != d.version(a))
    check("and its reports are old", len(d.read_project(a)["fresh"]["stale"]) == 2, d.read_project(a)["fresh"])

    srv = d.make_server([top], 0); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(path, method="GET", host=None):
        h = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        h.request(method, path, headers={"Host": host or f"127.0.0.1:{port}"}); r = h.getresponse(); return r.status, dict(r.getheaders()), r.read()
    check("local only", srv.server_address[0] == "127.0.0.1")
    s, h, body = get("/api/projects"); L = json.loads(body); i = next(x["id"] for x in L if x["folder"].endswith("/a"))
    check("list", s == 200 and len(L) == 3 and any(x["error"] for x in L), L)
    s, h, body = get(f"/api/project/{i}"); check("project", s == 200 and json.loads(body)["name"] == "<b>Demo</b>")
    s, h, body = get(f"/file/{i}/docs/a%20b%23%C3%BC.md"); check("odd file name", body == b"unicode", (s, body))
    s, h, body = get(f"/file/{i}/docs/page.html"); check("html is not run", h["Content-Type"].startswith("text/plain") and "sandbox" in h["Content-Security-Policy"], h)
    s, h, body = get(f"/file/{i}/analysis/usb.kipi-report.html"); csp = h["Content-Security-Policy"]
    check("KiPI report runs, shut in: no origin, no network", h["Content-Type"].startswith("text/html") and "sandbox allow-scripts;" in csp and "allow-same-origin" not in csp and "default-src 'none'" in csp and "connect-src" not in csp, h)
    s, h, body = get(f"/file/{i}/analysis/judge.svg"); check("svg cannot run scripts", "sandbox" in h["Content-Security-Policy"] and h["X-Content-Type-Options"] == "nosniff", h)
    for bad in ("../secret.txt", "..%2fsecret.txt", "%2e%2e/secret.txt", "docs/link.txt", ".env", "docs/.hid", "nope", "old/note.md"):
        s, _, body = get(f"/file/{i}/{bad}"); check("refused " + bad, s == 404 and b"SECRET" not in body, (s, body))
    for bad in ("/web/../dashboard.py", "/..%2fdashboard.py", "/api/project/zzz", "/file/zzz/x", "/file"):
        check("refused " + bad, get(bad)[0] == 404, get(bad)[0])
    check("foreign host refused", get("/api/projects", host="evil.example")[0] == 403)
    check("only GET", get("/api/projects", "POST")[0] in (405, 501) and get(f"/file/{i}/docs/new.md", "DELETE")[0] in (405, 501))
    for page in ("/", "/app.js", "/style.css"):
        s, h, body = get(page); check("page " + page, s == 200 and "default-src 'none'" in h["Content-Security-Policy"], (s, h))
    check("nothing loaded from the internet", not any(w in get(x)[2] for x in ("/", "/app.js", "/style.css") for w in (b"https://", b"http://cdn", b"innerHTML")))
    os.remove(os.path.join(a, "design.toml")); check("project removed while open", get(f"/api/project/{i}")[0] in (200, 404))
    srv.shutdown()

print("ok" if not fails else f"{len(fails)} failed: {', '.join(fails)}")
sys.exit(bool(fails))
