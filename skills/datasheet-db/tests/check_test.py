#!/usr/bin/env python3
"""Tests for the value check (check, fact, facts), for ask answering from checked facts, and for the MCP server.
A temporary library, no PDF tools needed. Exit 0 = pass."""
import json, os, sqlite3, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
DS, MCP = (os.path.join(HERE, "..", "scripts", n) for n in ("dsdb.py", "mcp_server.py"))
fails = []


def check(name, ok, detail=""):
    if not ok:
        fails.append(name); print("FAIL", name, "|", str(detail)[:600])


with tempfile.TemporaryDirectory() as home:
    env = {**os.environ, "DSDB_HOME": home}

    def run(*a):
        r = subprocess.run([sys.executable, DS, *map(str, a)], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr
    # a library made by an older dsdb.py: facts without page, quote and checked
    db = sqlite3.connect(os.path.join(home, "datasheets.db"))
    db.execute("create table facts(id integer primary key, part_id integer, doc_id integer, param text, value text, unit text, cond text, cite text, added_at text)")
    db.commit(); rc, out = run("init"); check("an older library still opens", rc == 0, out)

    def doc(i, name, mpn, pages):
        p = os.path.join(home, name); open(p, "w").write("x")
        db.execute("insert into docs(id,sha256,path,title,pages,category,verified) values(?,?,?,?,?,'Power/LDO',1)", (i, str(i), p, name, len(pages)))
        db.execute("insert into fts(text,doc_id) values(?,?)", ("\f".join(pages) + "\f", i))
        db.execute("insert into parts(id,mpn) values(?,?)", (i, mpn)); db.execute("insert into part_docs(part_id,doc_id) values(?,?)", (i, i)); db.commit()
    filler = "General description of the device and its many uses in portable equipment. " * 5
    doc(1, "Acme-LDO100.pdf", "LDO100DBVR", [filler + "LDO100", "",
        "Absolute Maximum Ratings\nInput voltage, VIN\n–0.3\n6.5\nV\nStorage temperature –65 to 150 °C\nOutput current 16.5 mA\nSupply 7V\nQuiescent current 25 µA\nResistance 1,000 Ω\nEnable pin EN\nCount 1 2\n" + filler])
    doc(2, "Acme-LDO200.pdf", "LDO200DBVR", [filler + "LDO200 Input voltage 20 V"])
    db.execute("insert into facts(part_id,doc_id,param,value,unit,cite) values(1,1,'old one','5','V','from before')"); db.commit()

    OK, NO, LOOK = 0, 1, 3
    sys.path.insert(0, os.path.dirname(DS)); sys.dont_write_bytecode = True
    import claims, dsdb
    def c(name, want, page, value, quote, *more, d=1):
        rc, out = run("check", d, page, "--value=" + value, "--quote=" + quote, *more)
        check(name, rc == want, (rc, out)); return out
    c("a value in a quote from the page passes", OK, 3, "150", "Storage temperature –65 to 150 °C")
    c("line breaks and spaces do not matter", OK, 3, "6.5", "Input voltage, VIN –0.3 6.5 V")
    c("a plain minus matches a typeset one", OK, 3, "-65", "Storage temperature -65 to 150 C".replace(" C", " °C"))
    c("a value that is not in the quote fails", NO, 3, "7.5", "Input voltage, VIN –0.3 6.5 V")
    c("a quote that is not on the page fails", NO, 3, "7.5", "Input voltage, VIN –0.3 7.5 V")
    c("the right quote on the wrong page fails", NO, 1, "6.5", "Input voltage, VIN –0.3 6.5 V")
    out = c("names the page that does hold the quote", NO, 1, "150", "Storage temperature –65 to 150 °C"); check("  page 3 named", "p.3" in out, out)
    c("6.5 is not found inside 16.5", NO, 3, "6.5", "6.5 mA")
    c("two numbers are not one", NO, 3, "12", "Count 12")
    c("a lost minus sign fails", NO, 3, "65", "Storage temperature –65 to 150 °C")
    c("a range needs both ends", OK, 3, "-65 to 150", "Storage temperature –65 to 150 °C")
    c("6.50 equals 6.5", OK, 3, "6.50", "–0.3 6.5 V")
    c("a thousands comma is not a decimal", OK, 3, "1000", "Resistance 1,000 Ω", "--unit", "ohm")
    c("the wrong unit fails", NO, 3, "25", "Quiescent current 25 µA", "--unit", "mA")
    c("the right unit passes, either micro sign", OK, 3, "25", "Quiescent current 25 μA", "--unit", "uA")
    check("a percentage inside the value is not its unit", claims.judge(["Vdd 1.8~3.3±5% V " + filler], 1, "1.8~3.3±5%", "Vdd 1.8~3.3±5% V", "V")[0] == "OK", "")
    check("+/- is a tolerance, not a minus", claims.judge(["within +/-2.5ppm always " + filler], 1, "±2.5", "within +/-2.5ppm always", "ppm")[0] == "OK", "")
    c("milli is not mega", NO, 3, "16.5", "Output current 16.5 mA", "--unit", "MA")
    c("a number in a part name is not a value", NO, 1, "100", "equipment. LDO100")
    c("words are compared too", OK, 3, "EN", "Enable pin EN"); c("other words fail", NO, 3, "SHDN", "Enable pin EN")
    c("an empty value fails", NO, 3, " ", "Enable pin EN"); c("a quote of only the number is too short", NO, 3, "7", "7")
    out = c("the other numbers of the row are pointed out", OK, 3, "6.5", "Input voltage, VIN –0.3 6.5 V"); check("  -0.3 named", "-0.3" in out, out)
    c("a quote in pieces must be looked at", LOOK, 3, "6.5", "Input voltage, VIN … 6.5 V")
    c("pieces that are not there fail", NO, 3, "6.5", "Output voltage … 6.5 V")
    c("a page without text must be looked at", LOOK, 2, "6.5", "VIN 6.5 V")
    check("a page outside the document fails", run("check", 1, 9, "--value=1", "--quote=x 1")[0] == NO, "")
    check("an unknown document fails", run("check", 77, 1, "--value=1", "--quote=x 1")[0] == NO, "")

    cols = ["Supply Voltage\nInput Voltage\nEquivalent Power\n5.5 V\n1.6 V rms\n17 dBm\n" + filler]; rows = "Supply Voltage    5.5 V\nInput Voltage    1.6 V rms\nEquivalent Power    17 dBm\n"
    check("a table row counts when the page is read row by row", claims.judge(cols, 1, "17", "Equivalent Power 17 dBm", "dBm")[0] == "NO" and claims.judge(cols, 1, "17", "Equivalent Power 17 dBm", "dBm", rows)[0] == "OK", "")
    check("  and a row with another row's value does not", claims.judge(cols, 1, "5.5", "Equivalent Power 5.5 V", "V", rows)[0] == "LOOK", "")
    check("  a quote over two lines is pointed out", "several lines" in claims.judge(cols, 1, "5.5", "5.5 V Input Voltage", "V", rows)[1] and "several" not in claims.judge(cols, 1, "17", "Equivalent Power 17 dBm", "dBm", rows)[1], "")
    check("wide gaps are shortened, columns stay apart", dsdb.tidy("  VIN            –0.3        6.5     V  \n\n\n\nTJ 150\n") == "VIN   –0.3   6.5   V\n\nTJ 150", repr(dsdb.tidy("  VIN            –0.3        6.5     V  \n\n\n\nTJ 150\n")))
    n = lambda: db.execute("select count(*) from facts").fetchone()[0]
    rc, out = run("fact", "LDO100DBVR", "VIN abs max", "6.5", "--unit", "V", "--doc", 1, "--page", 3, "--quote=Input voltage, VIN –0.3 6.5 V")
    check("a checked fact is recorded", rc == 0 and db.execute("select page, checked, cite from facts where param='VIN abs max'").fetchone() == (3, 1, "Acme-LDO100.pdf p.3"), (rc, out))
    k = n(); rc, out = run("fact", "LDO100DBVR", "VIN abs max", "9", "--unit", "V", "--doc", 1, "--page", 3, "--quote=Input voltage, VIN –0.3 6.5 V")
    check("a wrong value is refused and nothing is written", rc == NO and n() == k and db.execute("select value from facts where param='VIN abs max'").fetchone() == ("6.5",), (rc, out))
    check("a fact without page and quote is refused", run("fact", "LDO100DBVR", "x", "9", "--cite", "trust me")[0] != 0 and n() == k, "")
    rc, out = run("fact", "LDO200DBVR", "VIN abs max", "6.5", "--doc", 1, "--page", 3, "--quote=Input voltage, VIN –0.3 6.5 V")
    check("a document of another part is refused", rc == NO and n() == k, (rc, out))
    rc, out = run("fact", "LDO100DBVR", "Ts max", "150", "--doc", 1, "--page", 2, "--quote=Tstg 150")
    check("a page without text is not taken on trust", rc == LOOK and n() == k, (rc, out))
    rc, out = run("fact", "LDO100DBVR", "Ts max", "150", "--doc", 1, "--page", 2, "--eye")
    check("--eye records it as seen, not as checked", rc == 0 and db.execute("select checked from facts where param='Ts max'").fetchone() == (2,), (rc, out))
    rc, out = run("fact", "LDO100DBVR", "VIN abs max", "8", "--doc", 1, "--page", 3, "--quote=VIN 8 V", "--eye")
    check("--eye does not overrule a quote that is wrong", rc == NO, (rc, out))
    k = n(); run("fact", "LDO100DBVR", "vin ABS max", "-0.3", "--doc", 1, "--page", 3, "--quote=Input voltage, VIN –0.3 6.5 V")
    check("the same parameter is replaced, not doubled", n() == k and db.execute("select value from facts where param='vin ABS max'").fetchone() == ("-0.3",), "")
    run("fact", "LDO100DBVR", "VIN abs max", "6.5", "--unit", "V", "--doc", 1, "--page", 3, "--quote=Input voltage, VIN –0.3 6.5 V")

    rc, out = run("facts", "--unchecked"); check("facts from before are listed as unchecked", rc == 1 and "old one" in out and "VIN abs max" not in out, (rc, out))
    db.execute("update facts set value='6.9' where param='VIN abs max'"); db.commit()
    rc, out = run("facts", "--recheck"); check("recheck finds a value changed behind its back", rc == 1 and "6.9" in out, (rc, out))
    check("  and it no longer counts as checked", db.execute("select checked from facts where param='VIN abs max'").fetchone() == (0,), "")
    db.execute("update facts set value='6.5' where param='VIN abs max'"); db.commit(); run("facts", "--recheck")

    rc, out = run("ask", "LDO100 absolute maximum input voltage"); short = out
    check("ask answers from the checked fact first", out.startswith("fact LDO100DBVR VIN abs max = 6.5 V") and "checked" in out.splitlines()[0], out)
    check("  in a few lines, without snippets", len(out) < 500 and "General description" not in out, (len(out), out))
    check("  and leaves out facts that were not asked for", "old one" not in out and "more" in out, out)
    rc, out = run("ask", "LDO100 storage temperature"); check("other questions still get their pages", "p.3" in out and "storage" in out.lower() and "Leads" in out, out)
    rc, out = run("ask", "LDO100 old one"); check("an unchecked fact says so and does not replace the page", "not checked" in out and "Leads" in out, out)

    def talk(*msgs):
        r = subprocess.run([sys.executable, MCP], input="\n".join(m if isinstance(m, str) else json.dumps(m) for m in msgs) + "\n", capture_output=True, text=True, env=env, timeout=60)
        return [json.loads(x) for x in r.stdout.splitlines()], r
    call = lambda i, name, **a: {"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": a}}
    k = n()
    got, r = talk({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        call(3, "datasheet_ask", question="LDO100 absolute maximum input voltage"), call(4, "datasheet_page", doc=1, page=3),
        call(5, "datasheet_check", doc=1, page=3, value="-0.3", quote="Input voltage, VIN –0.3 6.5 V", unit="V"),
        call(6, "datasheet_check", doc=1, page=3, value="9", quote="Input voltage, VIN –0.3 6.5 V"),
        call(7, "datasheet_record_fact", part="LDO100DBVR", param="Iq", value="25", unit="uA", doc=1, page=3, quote="Quiescent current 25 µA"),
        call(8, "nonsense"), call(9, "datasheet_page", doc=1), "not json", {"jsonrpc": "2.0", "id": 10, "method": "ping"}, {"jsonrpc": "2.0", "id": 11, "method": "no/such"},
        call(12, "datasheet_ask", question="--help"), call(13, "datasheet_page", doc="x", page=1))
    by = {m.get("id"): m for m in got}; text = lambda i: by[i]["result"]["content"][0]["text"]
    check("MCP: starts and says how to use it", by[1]["result"]["protocolVersion"] == "2025-06-18" and "datasheet_check" in by[1]["result"]["instructions"], by.get(1))
    check("MCP: lists its tools", {t["name"] for t in by[2]["result"]["tools"]} == {"datasheet_ask", "datasheet_page", "datasheet_check", "datasheet_record_fact"}, by.get(2))
    check("MCP: ask gives what the command gives", text(3).strip() == short.strip(), text(3))
    check("MCP: page", "Quiescent current" in text(4), text(4))
    check("MCP: check passes and fails", text(5).startswith("OK") and not by[5]["result"].get("isError") and text(6).startswith("NO") and by[6]["result"]["isError"], (by[5], by[6]))
    check("MCP: records a fact", n() == k + 1, by[7])
    check("MCP: bad calls are errors and the server goes on", by[8].get("error") and (by[9].get("error") or by[9]["result"]["isError"]) and by[10]["result"] == {} and by[11]["error"]["code"] == -32601 and by[13].get("error"), (by[8], by[9], by[11]))
    check("MCP: text that looks like an option is only text", "usage:" not in text(12), text(12))
    check("MCP: nothing but JSON on stdout, nothing on stderr", not r.stderr, r.stderr)

print("datasheet-db check_test:", f"FAILED {len(fails)}" if fails else "passed"); sys.exit(bool(fails))
