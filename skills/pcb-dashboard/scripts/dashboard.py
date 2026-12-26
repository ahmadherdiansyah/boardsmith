#!/usr/bin/env python3
"""Show pcb-from-scratch projects and the datasheet library in a local web page. View only. Python 3.11+, standard library only.

    dashboard.py [FOLDER ...] [--port 8765] [--lang id|en] [--no-open]

FOLDER is a project, or a folder to look for projects in (default: here). Listens on this computer only.
Ctrl-C stops it.
"""
import argparse, hashlib, http.server, json, os, posixpath, re, sqlite3, subprocess, sys, urllib.parse, webbrowser

try:
    import tomllib
except ImportError:
    sys.exit("error: needs Python 3.11 or newer")

HERE = os.path.dirname(os.path.abspath(__file__))
FLOW = os.path.join(HERE, "..", "..", "pcb-from-scratch", "scripts")
sys.path.insert(0, FLOW)
try:
    from pcbflow import board_files, freshness, review
except ImportError:
    sys.exit(f"error: needs the pcb-from-scratch skill next to this one, with freshness() in {FLOW}/pcbflow.py")

import sheets

SKIP = {"node_modules", "__pycache__", "venv", "build"}
MAX_FILES, MAX_JSON, DEPTH = 5000, 8_000_000, 5
PAGE = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/sheets.js": ("sheets.js", "text/javascript"),
        "/style.css": ("style.css", "text/css")}
PAGE_CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
PDF_CSP = "default-src 'none'; style-src 'unsafe-inline'; object-src 'self'"
FILE_CSP = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"
# KiPI's report is a page with scripts (3D view). It runs without an origin and without any network access.
REPORT_CSP = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; worker-src blob:; "
              "style-src 'unsafe-inline'; img-src data: blob:; font-src data:")
REPORT = ".kipi-report.html"
SHOWN = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".svg": "image/svg+xml", ".pdf": "application/pdf"}
TEXT = {".md", ".txt", ".toml", ".yaml", ".yml", ".json", ".csv", ".py", ".js", ".html", ".htm", ".log", ".c", ".h", ".cpp", ".css", ".xml"}


def walk(folder, depth=99):
    """Files of one project: nothing hidden, no links, no copies of a project kept inside it."""
    for base, dirs, files in os.walk(folder):
        level = 0 if base == folder else os.path.relpath(base, folder).count(os.sep) + 1
        if level and "design.toml" in files:
            dirs[:] = []
            continue
        dirs[:] = [] if level >= depth else sorted(x for x in dirs if x not in SKIP and not x.startswith("."))
        for f in sorted(files):
            path = os.path.join(base, f)
            if not f.startswith(".") and not os.path.islink(path):
                yield path


def find_projects(roots):
    out = []
    for root in roots:
        root = os.path.realpath(os.path.expanduser(root))
        for base, dirs, files in os.walk(root):
            if "design.toml" in files:
                out.append(base)
                dirs[:] = []
                continue
            deep = 0 if base == root else os.path.relpath(base, root).count(os.sep) + 1
            dirs[:] = [] if deep >= DEPTH else sorted(x for x in dirs if x not in SKIP and not x.startswith("."))
    return list(dict.fromkeys(out))


def listing(folder):
    out = []
    for path in walk(folder):
        try:
            s = os.stat(path)
        except OSError:
            continue
        out.append({"path": os.path.relpath(path, folder).replace(os.sep, "/"), "size": s.st_size, "mtime": s.st_mtime})
        if len(out) >= MAX_FILES:
            break
    return out


BOARD = {}  # project folder -> its board file, which may lie outside the project


def board_times(folder):
    try:
        return [(f, os.path.getmtime(f)) for f in board_files(BOARD[folder])] if BOARD.get(folder) else []
    except OSError:
        return []


def version(folder, files=None):
    text = json.dumps([board_times(folder)] + [(f["path"], f["size"], f["mtime"]) for f in (listing(folder) if files is None else files)])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def place(at):
    ok = isinstance(at, (list, tuple)) and len(at) == 2 and all(isinstance(v, (int, float)) for v in at)
    return list(at) if ok else None


def read_judge(folder, f, data, names):
    out = {"path": f["path"], "mtime": f["mtime"], "counts": data.get("counts") or {}, "svg": None, "view": None,
           "drc": data.get("drc"), "not_judged": [c for c in data.get("coverage") or [] if not c.get("judged")], "findings": []}
    for x in data["findings"]:
        out["findings"].append({k: x.get(k) for k in ("id", "rule", "severity", "title", "evidence", "recommendation", "net", "layer", "waived")}
                               | {"at": place(x.get("at")), "refs": x.get("refs") or []})
    svg = f["path"][:-5] + ".svg"
    if svg in names:
        with open(os.path.join(folder, svg), encoding="utf-8", errors="replace") as fh:
            m = re.search(r'viewBox="([-\d.\s,e]+)"', fh.read(2000))
        view = [float(v) for v in re.split(r"[\s,]+", m.group(1).strip())] if m else []
        if len(view) == 4 and view[2] > 0 and view[3] > 0:
            out["svg"], out["view"] = svg, view
    return out


def read_kipi(f, data, names):
    """Paths in the file are beside it; only files this page lists are passed on."""
    here = lambda x: posixpath.normpath(posixpath.join(posixpath.dirname(f["path"]), x)) if isinstance(x, str) else None
    maps = [m | {"path": here(m.get("file"))} for m in data.get("maps") or [] if isinstance(m, dict)]
    rep = here(data.get("report"))
    return data | {"path": f["path"], "mtime": f["mtime"], "maps": [m for m in maps if m["path"] in names],
                   "report": rep if rep in names and rep.endswith(REPORT) else None}


def read_project(folder):
    files, d = listing(folder), {}
    names = {f["path"] for f in files}
    p = {"name": os.path.basename(folder), "folder": folder, "errors": [], "review": None,
         "project": {}, "requirements": {}, "decisions": [], "unverified": [], "judge": None, "kipi": [],
         "files": files, "cut": len(files) >= MAX_FILES}
    try:
        with open(os.path.join(folder, "design.toml"), "rb") as f:
            d = tomllib.load(f)
        p["project"], p["requirements"] = dict(d.get("project", {})), dict(d.get("requirements", {}))
        p["name"] = str(p["project"].get("name") or p["name"])
        p["review"] = review(d)
        p["decisions"] = [dict(x) for x in d.get("decision", [])]
        p["unverified"] = [f"{kind} {x.get('name') or '{} {}'.format(x.get('part', '?'), x.get('pin', '?'))}"
                           for kind in ("rail", "load", "pin") for x in d.get(kind, []) if not x.get("source")]
    except (OSError, tomllib.TOMLDecodeError, AttributeError, TypeError, ValueError) as e:
        p["errors"].append({"file": "design.toml", "text": str(e)})
        p["review"] = None
    try:
        p["fresh"] = freshness(folder, d)
    except (OSError, AttributeError, TypeError, ValueError) as e:
        p["fresh"] = {"board": None, "changed": None, "reports": 1, "stale": []}
        p["errors"].append({"file": "board", "text": str(e)})
    BOARD[folder] = p["fresh"]["board"]
    p["version"] = version(folder, files)
    for f in files:
        if not f["path"].endswith(".json") or f["size"] > MAX_JSON:
            continue
        ours = "judge" in os.path.basename(f["path"]) or "analysis/" in f["path"]
        try:
            with open(os.path.join(folder, f["path"]), encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                continue
            if data.get("schema") == "kipi-result/1":
                p["kipi"].append(read_kipi(f, data, names))
            elif isinstance(data.get("findings"), list) and "coverage" in data:
                if p["judge"] is None or f["mtime"] > p["judge"]["mtime"]:
                    p["judge"] = read_judge(folder, f, data, names)
        except (OSError, ValueError, AttributeError, TypeError, KeyError) as e:
            if ours:
                p["errors"].append({"file": f["path"], "text": str(e)})
    return p


def make_server(roots, port):
    def projects():
        return {hashlib.sha256(x.encode()).hexdigest()[:12]: x for x in find_projects(roots)}

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def reply(self, code, body, kind="application/json", csp="default-src 'none'"):
            body = body if isinstance(body, bytes) else json.dumps(body, default=str).encode()
            self.send_response(code)
            for k, v in (("Content-Type", kind + ("; charset=utf-8" if kind.startswith(("text/", "application/json")) else "")),
                         ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                         ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"), ("Content-Security-Policy", csp)):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            try:
                self.route()
            except (BrokenPipeError, ConnectionResetError):
                pass

        def route(self):
            # A web page elsewhere can point its own name at 127.0.0.1; refusing other names keeps it from reading projects.
            if self.headers.get("Host", "") not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
                return self.reply(403, {"error": "open this page as 127.0.0.1"})
            path = urllib.parse.urlsplit(self.path).path
            if path in PAGE:
                name, kind = PAGE[path]
                with open(os.path.join(HERE, "web", name), "rb") as f:
                    return self.reply(200, f.read(), kind, PAGE_CSP)
            parts = path.split("/", 3)
            if path == "/api/projects":
                out = []
                for i, folder in projects().items():
                    p = read_project(folder)
                    out.append({"id": i, "folder": folder, "name": p["name"], "error": p["errors"][0]["text"] if p["review"] is None and p["errors"] else "",
                                "now": p["review"] and p["review"]["now"], "holds": len(p["review"]["holds"]) if p["review"] else 0})
                return self.reply(200, out)
            if len(parts) == 4 and parts[1] == "api" and parts[2] in ("project", "version"):
                folder = projects().get(parts[3])
                if folder:
                    return self.reply(200, read_project(folder) if parts[2] == "project" else {"version": version(folder)})
            if len(parts) == 4 and parts[1] == "file":
                folder, rel = projects().get(parts[2]), urllib.parse.unquote(parts[3])
                if folder and any(f["path"] == rel for f in listing(folder)):  # only what the page lists
                    full, ext = os.path.join(folder, *rel.split("/")), os.path.splitext(rel)[1].lower()
                    kind = SHOWN.get(ext) or ("text/plain" if ext in TEXT else "application/octet-stream")
                    if rel.endswith(REPORT):
                        kind, csp = "text/html", REPORT_CSP
                    else:
                        csp = PDF_CSP if ext == ".pdf" else FILE_CSP
                    with open(full, "rb") as f:
                        return self.reply(200, f.read(), kind, csp)
            if path.startswith("/sheet/") or path in ("/api/library", "/api/ask") or path.startswith("/api/words/"):
                return self.sheet(path, urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query))
            self.reply(404, {"error": "not found"})

        def sheet(self, path, query):
            one = lambda k: query.get(k, [""])[0]
            c = None
            try:
                c = sheets.connect()
                if path == "/api/library":
                    return self.reply(200, sheets.library(c))
                if path == "/api/ask":
                    return self.reply(200, sheets.ask(c, one("q"), one("category"), bool(one("all"))))
                m = re.fullmatch(r"/sheet/(\d{1,9})/(?:(file)|(\d{1,5})\.png)|/api/words/(\d{1,9})/(\d{1,5})", path)
                doc, page = (int(m[1] or m[4]), int(m[3] or m[5] or 0)) if m else (0, 0)
                file = m and sheets.pdf(c, doc)
                if file and m[2]:
                    with open(file, "rb") as f:
                        return self.reply(200, f.read(), "application/pdf", PDF_CSP)
                if file and sheets.has_page(c, doc, page):
                    return self.reply(200, sheets.places(file, page, one("q"))) if m[4] else self.reply(200, sheets.picture(file, page), "image/png")
            except sheets.Missing as e:
                return self.reply(200, {"error": str(e)})
            except sqlite3.Error as e:
                return self.reply(500, {"error": "library", "text": str(e)})
            except (OSError, subprocess.SubprocessError):
                return self.reply(501, {"error": "no_pdf_tools"})
            finally:
                if c:
                    c.close()
            self.reply(404, {"error": "not found"})

    http.server.ThreadingHTTPServer.daemon_threads = True
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", nargs="*", default=["."]); ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--lang", choices=("id", "en")); ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args()
    for f in a.folder:
        if not os.path.isdir(os.path.expanduser(f)):
            sys.exit(f"error: no such folder: {f}")
    try:
        server = make_server(a.folder, a.port)
    except OSError as e:
        sys.exit(f"error: port {a.port}: {e.strerror}. It may already be running; or choose another with --port")
    url = f"http://127.0.0.1:{server.server_port}/" + (f"?lang={a.lang}" if a.lang else "")
    print(f"{len(find_projects(a.folder))} project(s): {url}", flush=True)
    if not a.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
