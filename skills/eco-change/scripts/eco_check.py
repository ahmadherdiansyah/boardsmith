#!/usr/bin/env python3
"""Check an engineering-change record and its artifact diffs.

    python eco_check.py --record change.yaml
    python eco_check.py --record change.yaml --old-bom old.csv --new-bom new.csv
    python eco_check.py --record change.yaml --board board.kicad_pcb

The record is the contract: id, title, reason, owner, date, class, affected
refs/nets, files, verification entries, rollback and approvals. The script
validates it, optionally diffs two BOM CSVs and checks that affected refs exist
on a KiCad board. It never runs the commands named in the record and never
edits the project.
"""
import argparse
import csv
import json
import os
import re
import sys

CLASSES = {"electrical", "mechanical", "firmware", "documentation", "mixed"}
STATUSES = {"pass", "fail", "not-run", "waived"}
REQUIRED = ("id", "title", "reason", "owner", "date", "class", "affected",
            "files", "verification", "rollback", "approvals")


def _split_flow(body):
    parts, depth, cur, quote = [], 0, "", None
    for ch in body:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote, cur = ch, cur + ch
        elif ch in "[{":
            depth, cur = depth + 1, cur + ch
        elif ch in "]}":
            depth, cur = depth - 1, cur + ch
        elif ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    if cur.strip():
        parts.append(cur)
    return parts


def _scalar(text):
    s = text.strip()
    if not s:
        return None
    if len(s) > 1 and s[0] in "\"'" and s[-1] == s[0]:
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        return [_scalar(p) for p in _split_flow(s[1:-1])]
    if s.startswith("{") and s.endswith("}"):
        out = {}
        for p in _split_flow(s[1:-1]):
            k, _, v = p.partition(":")
            out[k.strip()] = _scalar(v)
        return out
    low = s.lower()
    if low in ("true", "false"):
        return low == "true"
    if low in ("null", "~"):
        return None
    for cast in (int, float):
        try:
            return cast(s)
        except ValueError:
            pass
    return s


def _strip_comment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def _simple_yaml(text):
    """Block-YAML subset: mappings, lists, flow [..]/{..}, quotes, comments.

    Enough for an ECO record when PyYAML is missing (e.g. KiCad's Python, which
    is the one that has pcbnew for --board). Multi-line strings are not handled.
    """
    lines = []
    for raw in text.splitlines():
        line = _strip_comment(raw)
        if line.strip() and line.strip() != "---":
            lines.append([len(line) - len(line.lstrip(" ")), line.strip()])

    def is_item(i):
        return lines[i][1] == "-" or lines[i][1].startswith("- ")

    def node(i):
        return seq(i, lines[i][0]) if is_item(i) else mapping(i, lines[i][0])

    def mapping(i, indent):
        out = {}
        while i < len(lines) and lines[i][0] == indent and not is_item(i):
            key, _, rest = lines[i][1].partition(":")
            key, rest = key.strip(), rest.strip()
            i += 1
            if rest:
                out[key] = _scalar(rest)
            elif i < len(lines) and (lines[i][0] > indent
                                     or (lines[i][0] == indent and is_item(i))):
                out[key], i = node(i)
            else:
                out[key] = None
        return out, i

    def seq(i, indent):
        out = []
        while i < len(lines) and lines[i][0] == indent and is_item(i):
            rest = lines[i][1][1:].strip()
            if not rest:
                if i + 1 < len(lines) and lines[i + 1][0] > indent:
                    val, i = node(i + 1)
                else:
                    val, i = None, i + 1
            elif re.match(r"^[\w.-]+:(\s|$)", rest):
                # "- key: value" opens a mapping whose keys align after "- "
                lines[i] = [indent + len(lines[i][1]) - len(rest), rest]
                val, i = mapping(i, lines[i][0])
            else:
                val, i = _scalar(rest), i + 1
            out.append(val)
        return out, i

    if not lines:
        return {}
    return node(0)[0]


def load_yaml(path):
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    try:
        import yaml
    except Exception:
        yaml = None
    if yaml is not None:
        return yaml.safe_load(text)
    try:
        return json.loads(text)
    except ValueError:
        return _simple_yaml(text)


def read_bom(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        return {}
    lower = {k.lower(): k for k in rows[0]}
    ref_key = next((lower[k] for k in ("ref", "reference", "designator", "refdes") if k in lower), None)
    if not ref_key:
        raise SystemExit("%s: no Ref/Reference/Designator column" % path)
    value_key = next((lower[k] for k in ("value", "val") if k in lower), None)
    mpn_key = next((lower[k] for k in ("mpn", "manufacturer part", "part number") if k in lower), None)
    qty_key = next((lower[k] for k in ("qty", "quantity") if k in lower), None)
    out = {}
    for row in rows:
        ref = (row.get(ref_key) or "").strip()
        if not ref:
            continue
        out[ref] = {
            "value": (row.get(value_key) or "").strip() if value_key else "",
            "mpn": (row.get(mpn_key) or "").strip() if mpn_key else "",
            "qty": (row.get(qty_key) or "").strip() if qty_key else "",
        }
    return out


def diff_bom(old, new):
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    changed = []
    for ref in sorted(set(old) & set(new)):
        if old[ref] != new[ref]:
            changed.append((ref, old[ref], new[ref]))
    return added, removed, changed


def board_refs(path):
    try:
        import pcbnew
    except Exception:
        return None
    b = pcbnew.LoadBoard(path)
    return {fp.GetReference() for fp in b.GetFootprints()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--record", required=True)
    ap.add_argument("--old-bom")
    ap.add_argument("--new-bom")
    ap.add_argument("--board")
    ap.add_argument("--refs-file", help="text file with one reference per line, or a JSON list")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        rec = load_yaml(args.record)
    except Exception as e:
        print("FAIL: cannot read record: %s" % e)
        return 1
    if not isinstance(rec, dict):
        print("FAIL: record must be a mapping")
        return 1

    errors = []
    warnings = []
    for key in REQUIRED:
        if key not in rec:
            errors.append("missing field: " + key)
    if rec.get("class") not in CLASSES:
        errors.append("class must be one of %s" % sorted(CLASSES))
    aff = rec.get("affected") or {}
    if not isinstance(aff, dict):
        errors.append("affected must be a mapping with refs/nets")
        aff = {}
    refs = aff.get("refs") or []
    nets = aff.get("nets") or []
    if not refs and not nets:
        errors.append("affected.refs or affected.nets must name what changes")
    files = rec.get("files") or []
    if not isinstance(files, list) or not files:
        errors.append("files must list the changed project files")
    ver = rec.get("verification") or []
    if not isinstance(ver, list) or not ver:
        errors.append("verification must list at least one check")
    else:
        for i, v in enumerate(ver):
            where = "verification[%d]" % i
            if not isinstance(v, dict) or not v.get("check"):
                errors.append(where + ": needs a check name")
                continue
            if v.get("status") not in STATUSES:
                errors.append(where + ": status must be one of %s" % sorted(STATUSES))
            if v.get("status") == "fail":
                errors.append(where + ": a failed check blocks the change")
    if not rec.get("rollback"):
        errors.append("rollback is required")
    if not rec.get("approvals"):
        errors.append("approvals is required")

    refs_on_board = None
    if args.refs_file:
        with open(args.refs_file, encoding="utf-8") as fh:
            text = fh.read()
        try:
            refs_on_board = set(json.loads(text))
        except Exception:
            refs_on_board = {line.strip() for line in text.splitlines() if line.strip()}
    elif args.board:
        refs_on_board = board_refs(args.board)
        if refs_on_board is None:
            warnings.append("board check skipped: pcbnew is not available in this Python; "
                            "use --refs-file")
    if refs_on_board is not None:
        for ref in refs:
            if ref not in refs_on_board:
                errors.append("affected ref %s is not on the board" % ref)

    added = removed = changed = None
    if args.old_bom and args.new_bom:
        try:
            old = read_bom(args.old_bom)
            new = read_bom(args.new_bom)
            added, removed, changed = diff_bom(old, new)
            touched = set(added) | set(removed) | {c[0] for c in changed}
            missing = sorted(touched - set(refs))
            if missing:
                warnings.append("BOM changed refs not listed in affected.refs: " + ", ".join(missing[:20]))
        except Exception as e:
            errors.append("BOM diff failed: %s" % e)

    out = {
        "id": rec.get("id"), "title": rec.get("title"), "class": rec.get("class"),
        "errors": errors, "warnings": warnings,
        "affected_refs": refs, "affected_nets": nets,
        "bom": {"added": added or [], "removed": removed or [],
                "changed": [{"ref": c[0], "old": c[1], "new": c[2]} for c in (changed or [])]},
    }
    if args.json:
        print(json.dumps(out, indent=1))
    else:
        print("ECO: %s - %s (%s)" % (rec.get("id"), rec.get("title"), rec.get("class")))
        print("affected: %s%s" % (", ".join(refs) or "-", (" nets " + ", ".join(nets)) if nets else ""))
        if added is not None:
            print("BOM: +%d -%d ~%d" % (len(added), len(removed), len(changed)))
            for ref in added[:10]:
                print("  added   " + ref)
            for ref in removed[:10]:
                print("  removed " + ref)
            for ref, old_v, new_v in (changed or [])[:10]:
                print("  changed %s: %s -> %s" % (ref, old_v.get("value"), new_v.get("value")))
        for w in warnings:
            print("WARN:", w)
        for e in errors:
            print("FAIL:", e)
        print("%d blocker(s), %d warning(s)" % (len(errors), len(warnings)))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
