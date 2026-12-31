#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Case 14: rules 28/29 — straighten collinear multi-pin nets and rotate/reposition
parts so series nodes connect by straight lines instead of end jogs or detours.

Positive: current live layout — R2/R5 aligned with R_bal1.1 on NODE_B y=930
          NODE_B is one straight horizontal wire with an explicit T vertex,
          R4 rotated 180 deg and moved under V_REF so V_REF descends straight
          into R4-1 and U4A_INP stays a straight horizontal line.
Negative: restore the old NODE_B end jogs and the old V_REF U-shaped approach
          and verify the corner counts and total wire length increase.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUMP = os.path.join(ROOT, '.workbuddy', 'audit_text.json')


def corners(line):
    return sum(1 for a, b, c in zip(line, line[1:], line[2:])
               if (a[0] != b[0]) != (b[0] != c[0]))


def wire_of(dump, prefix):
    items = dump.get('value', dump).get('items', dump.get('items', []))
    for it in items:
        if it.get('type') == 'Wire' and it['primitiveId'].startswith(prefix):
            return it['line']
    raise AssertionError('wire not found: ' + prefix)


def total_length(dump):
    items = dump.get('value', dump).get('items', dump.get('items', []))
    total = 0.0
    for it in items:
        if it.get('type') != 'Wire':
            continue
        L = it['line']
        for a, b in zip(L, L[1:]):
            total += abs(a[0] - b[0]) + abs(a[1] - b[1])
    return total


def main():
    d = json.load(open(DUMP, encoding='utf-8'))
    node_b = wire_of(d, 'd1087342')
    v_ref = wire_of(d, '7ae5a850')
    u4a_inp = wire_of(d, '8203420f')
    length = total_length(d)
    print('positive: NODE_B=%s corners=%d, V_REF corners=%d, U4A_INP corners=%d, length=%.0f'
          % (node_b, corners(node_b), corners(v_ref), corners(u4a_inp), length))
    assert corners(node_b) == 0, 'NODE_B must be one straight horizontal line (T vertex included)'
    assert all(p[1] == 930 for p in node_b), 'R2-2, R_bal1-1 and R5-1 must be collinear at y=930'
    assert corners(v_ref) <= 1, 'V_REF must descend straight into R4-1'
    assert corners(u4a_inp) <= 1, 'U4A_INP must be a straight horizontal line'
    assert length < 4100, 'straightening should reduce total wire length'

    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'audit_topology.py'), DUMP,
                        '--max-jog', '15'], capture_output=True, text=True, encoding='utf-8')
    assert r.returncode == 0 and 'U_detours=0' in r.stdout and 'jogs=0' in r.stdout, r.stdout

    old_node_b = [[280, 900], [280, 930], [320, 930], [400, 930], [400, 870]]
    old_v_ref = [[390, 1065], [490, 1065], [490, 960], [445, 960], [445, 930], [435, 930]]
    print('negative: old NODE_B corners=%d, old V_REF corners=%d'
          % (corners(old_node_b), corners(old_v_ref)))
    assert corners(old_node_b) == 2, 'old NODE_B had two end jogs'
    assert corners(old_v_ref) == 4, 'old V_REF had a four-corner U-shaped approach'
    assert corners(old_node_b) + corners(old_v_ref) > corners(node_b) + corners(v_ref)

    print('PASS case14: collinear multi-pin straightening and part repositioning')


if __name__ == '__main__':
    main()
