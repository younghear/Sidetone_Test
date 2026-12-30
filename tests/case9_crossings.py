# -*- coding: utf-8 -*-
"""Case 9: rule 21 — place parts on the correct side so no foreign wire cuts a pin escape.

Positive: live Sidetone_Test dump after moving D3/D4 below the R1/R2 bridge ->
          0 pin-escape intrusions, 0 near-endpoints (3 structural legacy crossings
          reported for human review per rule 4).
Negative A: inject a foreign-net wire 5 px from R2.2 (280,1030) — the exact
            pattern seen when D3/D4 sat above the bridge and NODE_A ran at x=275
            -> PIN_ESCAPE_CROSS detected.
Negative B: inject a foreign-net wire endpoint 3 px from a same-region wire
            -> NEAR_ENDPOINT detected.
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_crossings as A  # noqa: E402

FIX = os.path.join(ROOT, 'tests', 'fixtures', 'text_dump_crossings.json')
PINS = os.path.join(ROOT, 'tests', 'fixtures', 'pins_crossings.json')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)


def main():
    dump = json.load(open(FIX, encoding='utf-8'))
    if isinstance(dump.get('value'), dict):
        dump = dump['value']
    pins = json.load(open(PINS, encoding='utf-8'))

    rep = A.audit(dump, pins)
    s = rep['summary']
    print('positive:', json.dumps(s, ensure_ascii=False))
    assert rep['passed'], s
    assert s['pin_escape_cross'] == 0 and s['near_endpoints'] == 0

    bad_a = copy.deepcopy(dump)
    bad_a['items'].append({'primitiveId': 'fake_intrusion', 'type': 'Wire',
                           'net': 'FAKE_NET', 'line': [[275, 990], [275, 1060]]})
    rep_a = A.audit(bad_a, pins)
    sa = rep_a['summary']
    print('negative A (pin-escape intrusion):', json.dumps(sa, ensure_ascii=False))
    assert not rep_a['passed']
    assert sa['pin_escape_cross'] >= 1
    assert any(x['pin'] == 'R2-2' for x in rep_a['pin_escape_cross']), \
        [x['pin'] for x in rep_a['pin_escape_cross']]

    bad_b = copy.deepcopy(dump)
    bad_b['items'].append({'primitiveId': 'fake_near', 'type': 'Wire',
                           'net': 'FAKE_NEAR', 'line': [[283, 900], [283, 920]]})
    rep_b = A.audit(bad_b, pins)
    sb = rep_b['summary']
    print('negative B (near foreign endpoint):', json.dumps(sb, ensure_ascii=False))
    assert not rep_b['passed']
    assert sb['near_endpoints'] >= 1

    json.dump(rep, open(os.path.join(OUT, 'case9_crossings.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('PASS case9: parts placed on the correct side, no pin-escape crossings')


if __name__ == '__main__':
    main()
