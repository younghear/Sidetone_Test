# -*- coding: utf-8 -*-
"""Case 1: strict rules 12/13 text-occlusion + minimum-clearance audit.

Run: python tests/case1_audit_text.py
Expected:
  - synthetic clean sample with >=5 px gaps -> 0/0/0 under default --clearance 5
  - legacy real sheet (0-overlap baseline) -> 0 real overlaps under --clearance 0,
    but flagged for insufficient clearance under default 5 px (proves stricter rule)
  - injected wire crossing a designator -> >=1 wire-text violation
  - injected wire passing 2 px beside a designator (no overlap) -> >=1 wire-text
    violation with overlap=False (proves clearance, not just overlap, is enforced)
"""
import copy
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'scripts', 'audit_text.py')
FX = os.path.join(ROOT, 'tests', 'fixtures')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)


def run_audit(dump, geom, report, extra_args=()):
    dp = os.path.join(OUT, 'case1_dump.json')
    with open(dp, 'w', encoding='utf-8') as f:
        json.dump(dump, f, ensure_ascii=False)
    r = subprocess.run([sys.executable, SCRIPT, dp, geom, '-o', report] + list(extra_args),
                       capture_output=True, text=True, encoding='utf-8')
    print(r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr)
        raise SystemExit('audit_text.py failed')
    return json.load(open(report, encoding='utf-8'))


def synthetic_clean():
    """A minimal sheet whose text boxes all keep >=8 px from wires/bodies/each other."""
    return {
        'ok': True,
        'attrs': [
            {'id': 'a1', 'key': 'Designator', 'value': 'R1', 'visible': True,
             'parent': 'c1', 'bbox': {'minX': 60, 'maxX': 70, 'minY': 10, 'maxY': 18}},
            {'id': 'a2', 'key': 'Name', 'value': '=10k', 'visible': True,
             'parent': 'c1', 'bbox': {'minX': 60, 'maxX': 78, 'minY': 28, 'maxY': 36}},
        ],
        'texts': [],
        'items': [
            {'primitiveId': 'w1', 'type': 'Wire', 'net': 'N1',
             'line': [[0, 100], [100, 100]]},
            {'primitiveId': 'n1', 'type': 'NetLabel', 'net': 'N1',
             'bbox': {'minX': 60, 'maxX': 90, 'minY': 60, 'maxY': 68}},
        ],
    }


def synthetic_geom():
    return {'R1': {'anchor': [20, 20], 'body': [0, 0, 40, 40], 'pins': []}}


def main():
    # 1) Positive: >=5 px clearance everywhere
    print('--- Case 1 positive: synthetic clean sheet (default --clearance 5) ---')
    with open(os.path.join(OUT, 'case1_syn_geom.json'), 'w', encoding='utf-8') as f:
        json.dump(synthetic_geom(), f)
    clean = run_audit(synthetic_clean(), os.path.join(OUT, 'case1_syn_geom.json'),
                      os.path.join(OUT, 'case1_positive_report.json'))
    s = clean['summary']
    assert s['clearance_px'] == 5.0, s
    assert s['wire_text_violations'] == 0 and s['body_text_violations'] == 0 \
        and s['text_text_violations'] == 0, s

    dump = json.load(open(os.path.join(FX, 'text_dump_minimal.json'), encoding='utf-8'))
    geom = os.path.join(FX, 'geom_minimal.json')

    # 2) Legacy real sheet: zero overlap at margin 0, flagged at margin 5
    print('--- Case 1 legacy baseline: Schematic2/P1_1 (0-overlap vs 5 px clearance) ---')
    leg0 = run_audit(dump, geom, os.path.join(OUT, 'case1_legacy_0.json'),
                     ['--clearance', '0'])['summary']
    leg5 = run_audit(dump, geom, os.path.join(OUT, 'case1_legacy_5.json'))['summary']
    assert leg0['wire_text_overlaps'] == 0, leg0
    assert leg0['body_text_overlaps'] == 0, leg0
    assert leg0['text_text_overlaps'] == 0, leg0
    assert leg5['wire_text_violations'] > 0, leg5  # old sheet is too cramped for new rule

    # Find a visible designator box to inject faults into
    target = None
    for a in dump['attrs']:
        if a.get('key') == 'Designator' and a.get('visible') and a.get('bbox'):
            bb = a['bbox']
            if bb['maxX'] - bb['minX'] > 2 and bb['maxY'] - bb['minY'] > 2:
                target = (a.get('value'), bb)
                break
    assert target is not None, 'no visible designator box found in fixture'
    label, bb = target

    # 3) Negative A: real wire crossing a designator
    bad = copy.deepcopy(dump)
    y = (bb['minY'] + bb['maxY']) / 2.0
    bad['items'].append({
        'primitiveId': 'injected-violation', 'type': 'Wire', 'net': 'INJECTED_FAULT',
        'line': [[bb['minX'] - 20, y], [bb['maxX'] + 20, y]],
    })
    print('--- Case 1 negative A: injected wire crossing designator %s ---' % label)
    neg = run_audit(bad, geom, os.path.join(OUT, 'case1_negative_report.json'))
    assert neg['summary']['wire_text_violations'] >= 1, neg['summary']
    assert neg['summary']['wire_text_overlaps'] >= 1, neg['summary']

    # 4) Negative B: wire 2 px away from designator (no overlap, but <5 px clearance)
    near = copy.deepcopy(dump)
    y2 = bb['minY'] - 2.0
    near['items'].append({
        'primitiveId': 'injected-clearance', 'type': 'Wire', 'net': 'INJECTED_NEAR',
        'line': [[bb['minX'] - 20, y2], [bb['maxX'] + 20, y2]],
    })
    print('--- Case 1 negative B: injected wire 2 px from designator %s (no overlap) ---' % label)
    nnear = run_audit(near, geom, os.path.join(OUT, 'case1_near_report.json'))
    hits = [h for h in nnear['wire_hits'] if h['wire_id'] == 'injected-clearance']
    assert len(hits) >= 1, nnear['summary']
    assert all(not h['overlap'] for h in hits), hits[:3]
    assert nnear['summary']['wire_text_overlaps'] == 0, nnear['summary']

    print('PASS case1: clean=0/0/0, legacy 0-overlap but %d clearance violations,'
          ' injected crossing=%d, injected 2px-near=%d (overlap=0)'
          % (leg5['wire_text_violations'], neg['summary']['wire_text_violations'], len(hits)))


if __name__ == '__main__':
    main()
