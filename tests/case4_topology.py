# -*- coding: utf-8 -*-
"""Case 4: rule 14 — minimize connection points / bends; T-junction over U detour.

Run: python tests/case4_topology.py
Expected: audit_topology detects the U-shaped detour in a synthetic 3-pin net and
          reports 0 on its T-branch equivalent; default tree_routing on the real
          88-component fixture beats star routing in total length and U detours.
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
import audit_topology  # noqa: E402


def synth_dump(wires):
    return {'value': {'items': [
        {'primitiveId': 'w%d' % i, 'type': 'Wire', 'net': n, 'line': pts}
        for i, (n, pts) in enumerate(wires)
    ]}}


def main():
    print('--- Case 4A: U detour vs T branch on the NODE_B topology ---')
    # Same 3 terminals: (320,900), (280,1030), (400,1010)
    u_wires = [
        ('NODE_B', [[280, 1030], [285, 1030], [325, 1030], [325, 905], [320, 905], [320, 900]]),
        ('NODE_B', [[325, 905], [355, 905], [355, 1010], [395, 1010], [400, 1010]]),
    ]
    t_wires = [
        ('NODE_B', [[320, 900], [320, 905], [325, 905], [325, 1010]]),
        ('NODE_B', [[325, 1010], [325, 1030], [280, 1030]]),
        ('NODE_B', [[325, 1010], [400, 1010]]),
    ]
    ru = audit_topology.audit(synth_dump(u_wires))
    rt = audit_topology.audit(synth_dump(t_wires))
    print('U detour: wires=%d length=%.1f junctions=%d U_detours=%d'
          % (ru['summary']['wire_objects'], ru['summary']['total_length'],
             ru['summary']['junction_points'], ru['summary']['u_detours']))
    print('T branch : wires=%d length=%.1f junctions=%d U_detours=%d'
          % (rt['summary']['wire_objects'], rt['summary']['total_length'],
             rt['summary']['junction_points'], rt['summary']['u_detours']))
    assert ru['summary']['u_detours'] == 1 and ru['detours'][0]['suggested_T'] == [325.0, 1010.0]
    assert rt['summary']['u_detours'] == 0
    assert rt['summary']['total_length'] < ru['summary']['total_length']

    print('--- Case 4B: default tree_routing vs legacy star on real fixture ---')
    results = {}
    for mode in ('star', 'tree'):
        p = json.load(open(os.path.join(FX, 'plan_case3.json'), encoding='utf-8'))
        p['tree_routing'] = (mode == 'tree')
        pf = os.path.join(OUT, 'case4_plan_%s.json' % mode)
        json.dump(p, open(pf, 'w', encoding='utf-8'))
        out = os.path.join(OUT, 'case4_route_%s.json' % mode)
        r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'route_schematic.py'),
                            os.path.join(FX, 'geom_v11.json'),
                            os.path.join(FX, 'nets_truth_v11.json'), pf, '-o', out],
                           capture_output=True, text=True, encoding='utf-8')
        assert r.returncode == 0, r.stderr
        routed = json.load(open(out, encoding='utf-8'))
        dump = {'value': {'items': [
            {'primitiveId': 'w%d' % i, 'type': 'Wire', 'net': w['net'], 'line': w['pts']}
            for i, w in enumerate(routed['wires']) ]}}
        rep = audit_topology.audit(dump)
        results[mode] = (routed, rep)
        s = rep['summary']
        print('%-4s: fail=%d wires=%d length=%.1f junctions=%d U_detours=%d'
              % (mode, len(routed['fail']), s['wire_objects'], s['total_length'],
                 s['junction_points'], s['u_detours']))
        assert routed['fail'] == []
        for w in routed['wires']:
            for a, b in zip(w['pts'], w['pts'][1:]):
                assert a[0] == b[0] or a[1] == b[1], 'diagonal in %s' % w['net']

    star, tree = results['star'][1]['summary'], results['tree'][1]['summary']
    assert tree['total_length'] < star['total_length'], 'tree routing must shorten wires'
    assert tree['u_detours'] <= star['u_detours'], 'tree routing must not add U detours'
    print('PASS case4: rule 14 topology audit detects U detour, T branch saves %.1f px (%.1f%%); '
          'tree routing saves %.1f px (%.1f%%) and %d U detours vs star'
          % (ru['summary']['total_length'] - rt['summary']['total_length'],
             100.0 * (ru['summary']['total_length'] - rt['summary']['total_length'])
             / ru['summary']['total_length'],
             star['total_length'] - tree['total_length'],
             100.0 * (star['total_length'] - tree['total_length']) / star['total_length'],
             star['u_detours'] - tree['u_detours']))


if __name__ == '__main__':
    main()
