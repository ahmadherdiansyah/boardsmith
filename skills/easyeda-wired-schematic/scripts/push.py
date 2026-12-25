#!/usr/bin/env python3
"""Write a wired_plan.json into the EasyEDA Pro project open in the current session, then verify it.

usage: push.py OUTDIR [--pages P1,P2] [--no-clear]

OUTDIR is the folder wired_router.py wrote (wired_plan.json, intended_nets.json). For each page of the plan:
  1. back up the project's sch/ folder to OUTDIR/backup-<time>/ (once)
  2. create the page if it does not exist
  3. clear it: every part except those marked "existing", every net flag, every wire   (skip with --no-clear)
  4. place the parts and check every pin against the plan
  5. power symbols and no-connect marks
  6. wires, each carrying its net; names hidden except one per net; save the page
Then: passive names (={Value}), netlist vs intended_nets.json, DRC, PNG of each page into OUTDIR/png/.
Exit 0 only when every step reported no error and the netlist matches.

Needs the easyeda-pro-cli skill next to this one (inv.sh, passive_names.js, netlist.js, drc.js, export_png.js, cmpnet.py).
"""
import json, os, shutil, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CLI = HERE.parents[1] / 'easyeda-pro-cli' / 'scripts'
INV = CLI / 'inv.sh'


def inv(js, args=None, timeout=600000):
    cmd = [str(INV), str(js)] + ([json.dumps(args)] if args is not None else ['']) + [str(timeout)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise SystemExit(f'{Path(js).name}: no JSON from EasyEDA: {r.stdout[:400]} {r.stderr[:400]}')
    if not out.get('ok'):
        raise SystemExit(f'{Path(js).name}: {json.dumps(out)[:600]}')
    return out['value']


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1]).resolve()
    only = None
    if '--pages' in sys.argv:
        only = sys.argv[sys.argv.index('--pages') + 1].split(',')
    clear = '--no-clear' not in sys.argv
    plan = json.load(open(out / 'wired_plan.json'))
    pages = [p for p in plan if only is None or p in only]
    problems = []

    info = inv(CLI / 'js' / 'info.js')
    print('project', info['project'], info['projectId'])
    # 1. backup: find the project folder from the session list
    exe = os.environ.get('EASYEDA_BIN', '/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro')
    lst = json.loads(subprocess.run([exe, 'session', 'list'], capture_output=True, text=True).stdout)
    paths = [s['path'] for s in lst['value'] if s['status'] == 'alive' and s.get('path') and info['project'] in s['path']]
    if paths:
        proj = Path(paths[0]).parent
        bk = out / f'backup-{time.strftime("%Y%m%d-%H%M%S")}'
        shutil.copytree(proj / 'sch', bk / 'sch')
        print('backup', bk)
    else:
        print('WARNING: project folder not found from the session list; no backup made')

    # 2. pages
    have = {n for s in info['schematics'] for n, _ in s['pages']}
    missing = [p for p in pages if p not in have]
    if missing:
        print('create pages', inv(HERE / 'js' / 'pages.js', {'create': missing}))

    for pg in pages:
        d = plan[pg]
        keep = [r for r, v in d.get('existing', {}).items() if v]
        if clear:
            v = inv(HERE / 'js' / 'clear_page.js', {'page': pg, 'keep': keep})
            print(pg, 'cleared', {k: v[k] for k in ('parts', 'flags', 'wires', 'left', 'wiresLeft')})
            problems += [f'{pg} clear: {e}' for e in v['errs']]
        v = inv(HERE / 'js' / 'place.js', {'page': pg, 'parts': d['parts'], 'existing': d.get('existing', {})})
        print(pg, 'placed', v['n'], 'of', len(d['parts']))
        problems += [f'{pg} place: {e}' for e in v['errs']]
        ids = v['out']
        v = inv(HERE / 'js' / 'flags_nc.js', {'page': pg, 'flags': d['flags'], 'nc': d['nc'], 'ids': ids})
        print(pg, 'symbols', v['flags'], 'no-connects', v['nc'])
        problems += [f'{pg} flags: {e}' for e in v['errs']]
        v = inv(HERE / 'js' / 'wires.js', {'page': pg, 'wires': d['wires']})
        print(pg, 'wires', v['added'], 'names shown', v['shown'], 'hidden', v['hidden'], 'saved', v['saved'])
        problems += [f'{pg} wires: {e}' for e in v['errs']]
        if v['added'] != len(d['wires']):
            problems.append(f'{pg}: {v["added"]} of {len(d["wires"])} wires added')

    print('passive names', inv(CLI / 'js' / 'passive_names.js', {'pages': pages}))
    nl = out / 'netlist.json'
    nl.write_text(json.dumps({'ok': True, 'value': inv(CLI / 'js' / 'netlist.js', {'page': pages[0]})}))
    refs = ['--refs', ','.join(r for pg in pages for r in plan[pg]['parts'])] if only else []
    r = subprocess.run([sys.executable, str(CLI / 'cmpnet.py'), str(nl), str(out / 'intended_nets.json')] + refs, capture_output=True, text=True)
    print(r.stdout.strip())
    if r.returncode:
        problems.append('netlist does not match intended_nets.json')
    drc = inv(CLI / 'js' / 'drc.js')
    counts = {}
    for x in drc:
        counts[f"{x['type']}:{x['rule']}"] = counts.get(f"{x['type']}:{x['rule']}", 0) + 1
    print('DRC', counts or 'clean')
    (out / 'png').mkdir(exist_ok=True)
    for pg in pages:
        inv(CLI / 'js' / 'export_png.js', {'page': pg, 'out': str(out / 'png' / f'{pg}.png')})
    print('PNG in', out / 'png')
    if problems:
        print('PROBLEMS:\n  ' + '\n  '.join(problems))
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
