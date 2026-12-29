# -*- coding: utf-8 -*-
"""Case 7: rule 17 — connect every connectable pin directly; NetLabels must be anchored
on their own wires; unused pins must be marked NC.

Positive: live Sidetone_Test dump (direct J1<->D_bridge TIP/RING wiring, all 37 labels
anchored on their wires, 31 power/GND flags, 4 explicitly NC pins) -> 0 violations.
Negative: inject a detached NetLabel, an orphan flag, a dangling wire end and a power
NetLabel -> all detected.
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_connectivity as A  # noqa: E402

FIX = os.path.join(ROOT, 'tests', 'fixtures', 'text_dump_connectivity.json')
GEOM = os.path.join(ROOT, 'tests', 'fixtures', 'geom_connectivity.json')
PINS = os.path.join(ROOT, 'tests', 'fixtures', 'pins_connectivity.json')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)


def main():
    dump = json.load(open(FIX, encoding='utf-8'))
    if isinstance(dump, dict) and 'value' in dump and isinstance(dump['value'], dict):
        dump = dump['value']
    geom = json.load(open(GEOM, encoding='utf-8'))
    pins = json.load(open(PINS, encoding='utf-8'))
    if isinstance(pins, dict) and 'value' in pins and isinstance(pins['value'], dict):
        pins = pins['value']

    rep = A.audit(dump, geom, pins)
    s = rep['summary']
    print('positive:', json.dumps(s, ensure_ascii=False))
    assert rep['passed'], s
    assert s['detached_labels'] == 0 and s['orphan_flags'] == 0
    assert s['dangling_stubs'] == 0 and s['power_netlabels'] == 0
    assert {p['pin'] for p in rep['floating_pins']} == {'J1-3', 'J1-4', 'T1-5', 'T1-6'}

    bad = copy.deepcopy(dump)
    bad['items'].append({'primitiveId': 'fake_detached', 'type': 'NetLabel', 'net': 'TIP',
                         'x': 2500, 'y': 2500, 'rotation': 0, 'parentId': 'unknown'})
    bad['items'].append({'primitiveId': 'fake_flag', 'type': 'NetFlag', 'net': 'AGND',
                         'x': 2600, 'y': 2600, 'rotation': 0})
    bad['items'].append({'primitiveId': 'fake_wire', 'type': 'Wire', 'net': 'TEST_STUB',
                         'line': [[2700, 2700], [2700, 2720]]})
    bad['items'].append({'primitiveId': 'fake_pwr_lbl', 'type': 'NetLabel', 'net': 'AGND',
                         'x': 2800, 'y': 2800, 'rotation': 0, 'parentId': 'unknown'})
    rep2 = A.audit(bad, geom, pins)
    s2 = rep2['summary']
    print('negative:', json.dumps(s2, ensure_ascii=False))
    assert not rep2['passed']
    assert s2['detached_labels'] >= 2 and s2['orphan_flags'] == 1
    assert s2['dangling_stubs'] >= 1 and s2['power_netlabels'] == 1

    json.dump(rep, open(os.path.join(OUT, 'case7_connectivity.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('PASS case7: all connectable pins wired, NetLabels anchored, NC pins explicit')


if __name__ == '__main__':
    main()
