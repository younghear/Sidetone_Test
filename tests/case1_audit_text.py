# -*- coding: utf-8 -*-
"""Case 1: strict rules 12/13 text-occlusion audit (positive + negative test).

Run: python tests/case1_audit_text.py
Expected: positive sample has 0 wire-text / 0 body-text / 0 text-text violations;
          an injected wire crossing a designator is detected (>= 1 wire-text violation).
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


def run_audit(dump, geom, report):
    dp = os.path.join(OUT, 'case1_dump.json')
    with open(dp, 'w', encoding='utf-8') as f:
        json.dump(dump, f, ensure_ascii=False)
    r = subprocess.run([sys.executable, SCRIPT, dp, geom, '-o', report],
                       capture_output=True, text=True, encoding='utf-8')
    print(r.stdout.strip())
    if r.returncode != 0:
        print(r.stderr.strip(), file=sys.stderr)
        raise SystemExit('audit_text.py failed')
    return json.load(open(report, encoding='utf-8'))['summary']


def main():
    dump = json.load(open(os.path.join(FX, 'text_dump_minimal.json'), encoding='utf-8'))
    geom = os.path.join(FX, 'geom_minimal.json')

    print('--- Case 1 positive: clean routed sheet (Schematic2/P1_1, 35 components) ---')
    pos = run_audit(dump, geom, os.path.join(OUT, 'case1_positive_report.json'))
    assert pos['texts'] > 0 and pos['wires'] > 0 and pos['bodies'] == 35, pos
    assert pos['wire_text_violations'] == 0, pos
    assert pos['body_text_violations'] == 0, pos
    assert pos['text_text_violations'] == 0, pos

    # Negative: inject one horizontal wire crossing a visible DESIGNATOR text box.
    bad = copy.deepcopy(dump)
    target = None
    for a in bad['attrs']:
        if a.get('key') == 'Designator' and a.get('visible') and a.get('bbox'):
            bb = a['bbox']
            if bb['maxX'] - bb['minX'] > 2 and bb['maxY'] - bb['minY'] > 2:
                target = (a.get('value'), bb)
                break
    assert target is not None, 'no visible designator box found in fixture'
    label, bb = target
    y = (bb['minY'] + bb['maxY']) / 2.0
    bad['items'].append({
        'primitiveId': 'injected-violation',
        'type': 'Wire',
        'net': 'INJECTED_FAULT',
        'line': [[bb['minX'] - 20, y], [bb['maxX'] + 20, y]],
    })
    print('--- Case 1 negative: injected wire crossing designator %s ---' % label)
    neg = run_audit(bad, geom, os.path.join(OUT, 'case1_negative_report.json'))
    assert neg['wire_text_violations'] >= 1, neg

    print('PASS case1: clean=0/0/0, injected wire-text=%d' % neg['wire_text_violations'])


if __name__ == '__main__':
    main()
