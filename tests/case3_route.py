# -*- coding: utf-8 -*-
"""Case 3: A* orthogonal routing with body / pin-bar / fixed-text avoidance,
plus the explicit-channel fallback for A*-blocked local nets.

Run: python tests/case3_route.py
Expected: baseline plan reports 2 A* failures on U4D_INP; adding the documented
          explicit corridor yields 0 failures, 0 diagonals, and all 246 pins reached.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, 'scripts')
FX = os.path.join(ROOT, 'tests', 'fixtures')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, SCRIPTS)
import board_model  # noqa: E402


def route(plan, out):
    # Case 3 documents the classic star-routing A* corridor fallback; force it off
    # so the baseline failure / explicit-corridor contrast stays reproducible.
    p = json.load(open(plan, encoding='utf-8'))
    p['tree_routing'] = False
    star_plan = os.path.join(OUT, 'star_' + os.path.basename(plan))
    json.dump(p, open(star_plan, 'w', encoding='utf-8'))
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'route_schematic.py'),
                        os.path.join(FX, 'geom_v11.json'),
                        os.path.join(FX, 'nets_truth_v11.json'),
                        star_plan, '-o', out],
                       capture_output=True, text=True, encoding='utf-8')
    assert r.returncode == 0, r.stderr
    return json.load(open(out, encoding='utf-8'))


def main():
    print('--- Case 3 baseline: pure A* (plan_v12.json) ---')
    base = route(os.path.join(FX, 'plan_v12.json'), os.path.join(OUT, 'case3_baseline.json'))
    print('wires=%d labels=%d flags=%d fail=%d' %
          (len(base['wires']), len(base['labels']), len(base['flags']), len(base['fail'])))
    assert len(base['fail']) == 2 and all(f['net'] == 'U4D_INP' for f in base['fail']), base['fail']

    print('--- Case 3 fallback: explicit corridor for U4D_INP (plan_case3.json) ---')
    res = route(os.path.join(FX, 'plan_case3.json'), os.path.join(OUT, 'case3_route.json'))
    print('wires=%d labels=%d flags=%d fail=%d' %
          (len(res['wires']), len(res['labels']), len(res['flags']), len(res['fail'])))
    assert res['fail'] == [], res['fail'][:5]

    for w in res['wires']:
        for a, b in zip(w['pts'], w['pts'][1:]):
            assert a[0] == b[0] or a[1] == b[1], 'diagonal in %s' % w['net']

    B = board_model.load(os.path.join(FX, 'geom_v11.json'),
                         os.path.join(FX, 'nets_truth_v11.json'))
    endpoints = set()
    anchors = set()
    for w in res['wires']:
        endpoints.update(tuple(p) for p in w['pts'])
    for it in res['labels'] + res['flags']:
        anchors.add((int(it['x']), int(it['y'])))
    missing = [rp for rp in B.PIN2NET
               if (B.P[rp]['x'], B.P[rp]['y']) not in endpoints
               and (B.P[rp]['x'], B.P[rp]['y']) not in anchors]
    assert not missing, 'pins not reached: %s' % missing[:10]
    print('PASS case3: A* detected 2 blocked U4D_INP links; explicit corridor -> fail=0, '
          'diagonals=0, components=%d, nets=%d, pins=%d'
          % (len(B.BODY), len(B.NETS), len(B.PIN2NET)))


if __name__ == '__main__':
    main()
