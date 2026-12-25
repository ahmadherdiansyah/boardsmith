#!/usr/bin/env python3
"""Check that a hardware documentation set exists and has its required sections.

    python docs_check.py --dir docs/ [--manifest manifest.yaml] [--json]

Default manifest (override with YAML):

    required:
      README.md: [Overview, Pinout, Revision]
      pinout.md: [Pinout]
      test-report.md: [Test, Result, Instrument]
      revision.md: [Revision, Change]

It checks presence and heading keywords, not prose quality. Exit 1 when a file
or required section is missing.
"""
import argparse
import json
import os
import sys

DEFAULT = {
    "required": {
        "README.md": ["Overview", "Pinout", "Revision"],
        "pinout.md": ["Pinout"],
        "test-report.md": ["Test", "Result", "Instrument"],
        "revision.md": ["Revision", "Change"],
    }
}


def load_manifest(path):
    try:
        import yaml
    except Exception:
        raise SystemExit("--manifest needs PyYAML")
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def headings(text):
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            out.append(line.lstrip("#").strip())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", default=".")
    ap.add_argument("--manifest")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    manifest = load_manifest(args.manifest) if args.manifest else DEFAULT
    required = manifest.get("required") or {}
    missing_files = []
    missing_sections = []
    present = []
    for name, sections in required.items():
        path = os.path.join(args.dir, name)
        if not os.path.isfile(path):
            missing_files.append(name)
            continue
        try:
            text = open(path, encoding="utf-8", errors="replace").read()
        except OSError as e:
            missing_files.append("%s (%s)" % (name, e))
            continue
        present.append(name)
        heads = [h.lower() for h in headings(text)]
        for sec in sections:
            if not any(sec.lower() in h for h in heads):
                missing_sections.append({"file": name, "section": sec})
    out = {"dir": os.path.abspath(args.dir), "present": present,
           "missing_files": missing_files, "missing_sections": missing_sections}
    if args.json:
        print(json.dumps(out, indent=1))
    else:
        print("docs:", out["dir"])
        print("present:", ", ".join(present) or "(none)")
        for f in missing_files:
            print("MISSING file:", f)
        for m in missing_sections:
            print("MISSING section: %s -> %s" % (m["file"], m["section"]))
        if not missing_files and not missing_sections:
            print("OK: required files and sections present")
    return 1 if (missing_files or missing_sections) else 0


if __name__ == "__main__":
    sys.exit(main())
