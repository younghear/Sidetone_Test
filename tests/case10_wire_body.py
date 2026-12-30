# -*- coding: utf-8 -*-
"""Case 10: rule 1 — no wire may pass over a component symbol body; rule 23 crossing plan.

Positive: live Sidetone_Test dump after moving R_bal1 down 40 px and flipping J_MIC
          -> wire_body_cross = 0, pin_escape_cross = 0, near_endpoints = 0,
             and every structural crossing carries a nearest-anchor plan.
Negative A: inject the exact user-screenshot defect — V_REF horizontal wire
            [[170,865],[435,865]] through R_bal1 body (316,860,324,880)
            -> WIRE_BODY_CROSS detected.
Negative B: inject a wire through J_MIC header body (790,880,810,920) starting
            from an outside pin (780,900) -> WIRE_BODY_CROSS detected (no own-pin
            escape exemption because the pin is outside the body outline).
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_crossings as A  # noqa: E402

# sync_wires.py rebuilds canonical Wire polylines from the saved P1.esch2
DUMP = os.path.join(ROOT, '.workbuddy', 'audit_text.json')
PINS = os.path.join(ROOT, '.workbuddy', 'pins_now.json')
GEOM = os.path.join(ROOT, '.workbuddy', 'geom_flat.json')
if not os.path.exists(GEOM):
    GEOM = os.path.join(ROOT, 'tests', 'fixtures', 'geom_rules1819.json')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)


def main():
    dump = json.load(open(DUMP, encoding='utf-8'))
    if isinstance(dump.get('value'), dict):
        dump = dump['value']
    pins = json.load(open(PINS, encoding='utf-8'))
    geom = json.load(open(GEOM, encoding='utf-8'))

    rep = A.audit(dump, pins, geom)
    s = rep['summary']
    print('positive:', json.dumps(s, ensure_ascii=False))
    assert rep['passed'], s
    assert s['wire_body_cross'] == 0
    assert s['pin_escape_cross'] == 0 and s['near_endpoints'] == 0
    assert all('plan' in c and 'nearest_anchor' in c['plan'] for c in rep['crossings'])

    bad_a = copy.deepcopy(dump)
    bad_a['items'].append({'primitiveId': 'fake_vref_body', 'type': 'Wire',
                           'net': 'V_REF', 'line': [[170, 865], [435, 865]]})
    bad_geom = copy.deepcopy(geom)
    bad_geom['R_bal1']['geom'] = [{'bodyBBox': {'minX': 316, 'minY': 860,
                                                 'maxX': 324, 'maxY': 880}}]
    rep_a = A.audit(bad_a, pins, bad_geom)
    sa = rep_a['summary']
    print('negative A (V_REF through R_bal1 body):', json.dumps(sa, ensure_ascii=False))
    assert not rep_a['passed']
    assert sa['wire_body_cross'] >= 1
    assert any(x['component'] == 'R_bal1' for x in rep_a['wire_body_cross'])

    bad_b = copy.deepcopy(dump)
    bad_b['items'].append({'primitiveId': 'fake_mic_body', 'type': 'Wire',
                           'net': 'MIC_MOD_OUT', 'line': [[780, 900], [880, 900]]})
    rep_b = A.audit(bad_b, pins, geom)
    sb = rep_b['summary']
    print('negative B (wire through J_MIC header body):', json.dumps(sb, ensure_ascii=False))
    assert not rep_b['passed']
    assert any(x['component'] == 'J_MIC' for x in rep_b['wire_body_cross'])

    json.dump(rep, open(os.path.join(OUT, 'case10_wire_body.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('PASS case10: no wire over symbol body, crossing plan available')


if __name__ == '__main__':
    main()
