# -*- coding: utf-8 -*-
"""Case 5: rule 15 — detect unnecessary small jogs, verify straight-line fix.

Run: python tests/case5_jog.py
Expected: audit_topology reports the 5 px NODE_B dog-leg as a SMALL_JOG, and 0 jogs
          after aligning the trunk x with the resistor pin column (straight wire).
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_topology  # noqa: E402


def synth_dump(wires):
    return {'value': {'items': [
        {'primitiveId': 'w%d' % i, 'type': 'Wire', 'net': n, 'line': pts}
        for i, (n, pts) in enumerate(wires)
    ]}}


def main():
    print('--- Case 5A: 5 px NODE_B dog-leg vs aligned straight trunk ---')
    jog_wires = [
        ('NODE_B', [[320, 900], [320, 905], [325, 905], [325, 1010]]),
        ('NODE_B', [[325, 1010], [400, 1010]]),
        ('NODE_B', [[325, 1010], [325, 1030], [280, 1030]]),
    ]
    straight_wires = [
        ('NODE_B', [[320, 900], [320, 1010]]),
        ('NODE_B', [[320, 1010], [400, 1010]]),
        ('NODE_B', [[320, 1010], [320, 1030], [280, 1030]]),
    ]
    rj = audit_topology.audit(synth_dump(jog_wires))
    rs = audit_topology.audit(synth_dump(straight_wires))
    print('jog      : length=%.1f U_detours=%d jogs=%d'
          % (rj['summary']['total_length'], rj['summary']['u_detours'], rj['summary']['jogs']))
    print('straight : length=%.1f U_detours=%d jogs=%d'
          % (rs['summary']['total_length'], rs['summary']['u_detours'], rs['summary']['jogs']))
    assert rj['summary']['jogs'] == 1
    j = rj['jogs'][0]
    assert j['net'] == 'NODE_B' and j['orientation'] == 'H'
    assert j['span'] == [320.0, 325.0] and max(j['side_lengths']) >= 100
    assert rs['summary']['jogs'] == 0 and rs['summary']['u_detours'] == 0
    assert rs['summary']['total_length'] < rj['summary']['total_length']

    print('--- Case 5B: CLI exit code is non-zero on jog, zero when clean ---')
    dump_path = os.path.join(ROOT, 'tests', 'out', 'case5_jog_dump.json')
    os.makedirs(os.path.dirname(dump_path), exist_ok=True)
    json.dump(synth_dump(jog_wires), open(dump_path, 'w', encoding='utf-8'))
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'audit_topology.py'),
                        dump_path], capture_output=True, text=True, encoding='utf-8')
    assert r.returncode == 1 and 'SMALL_JOG NODE_B' in r.stdout
    json.dump(synth_dump(straight_wires), open(dump_path, 'w', encoding='utf-8'))
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'audit_topology.py'),
                        dump_path], capture_output=True, text=True, encoding='utf-8')
    assert r.returncode == 0 and 'jogs=0' in r.stdout
    print('PASS case5: rule 15 jog detection works; aligning the trunk removes the dog-leg '
          'and saves %.1f px' % (rj['summary']['total_length'] - rs['summary']['total_length']))


if __name__ == '__main__':
    main()
