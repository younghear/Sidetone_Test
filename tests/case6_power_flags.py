# -*- coding: utf-8 -*-
"""Case 6: rule 16 — power / ground nets must use dedicated circuit symbols (NetFlag),
not NetLabel net numbers; every NetFlag must be anchored on a same-net wire.

Positive: live Sidetone_Test dump (31 flags, 40 signal NetLabels) -> 0 violations.
Negative: inject a NetLabel on AGND and a floating +5V_IN flag -> both detected.
"""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import audit_power_flags as A  # noqa: E402

FIX = os.path.join(ROOT, 'tests', 'fixtures', 'text_dump_power_flags.json')
OUT = os.path.join(ROOT, 'tests', 'out')
os.makedirs(OUT, exist_ok=True)


def main():
    dump = json.load(open(FIX, encoding='utf-8'))
    if isinstance(dump, dict) and 'value' in dump and isinstance(dump['value'], dict):
        dump = dump['value']

    rep = A.audit(dump)
    s = rep['summary']
    print('positive: power_nets=%d netflags=%d netlabels=%d violations=%d floating=%d'
          % (len(s['power_nets']), s['netflags'], s['netlabels'],
             s['netlabel_violations'], s['floating_flags']))
    print('  power nets:', ', '.join(s['power_nets']))
    assert s['ok'], s
    assert s['netflags'] == 31 and s['netlabel_violations'] == 0 and s['floating_flags'] == 0

    bad = copy.deepcopy(dump)
    bad['items'].append({'primitiveId': 'fake_label', 'type': 'NetLabel',
                         'net': 'AGND', 'x': 500, 'y': 500})
    bad['items'].append({'primitiveId': 'fake_flag', 'type': 'NetFlag',
                         'net': '+5V_IN', 'x': 2500, 'y': 2500})
    rep2 = A.audit(bad)
    s2 = rep2['summary']
    print('negative: netlabel_violations=%d floating_flags=%d'
          % (s2['netlabel_violations'], s2['floating_flags']))
    assert s2['netlabel_violations'] == 1 and s2['floating_flags'] == 1
    assert any(v['primitiveId'] == 'fake_label' for v in rep2['netlabel_violations'])
    assert any(v['primitiveId'] == 'fake_flag' for v in rep2['floating_flags'])

    json.dump(rep, open(os.path.join(OUT, 'case6_power_flags.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print('PASS case6: power/GND symbols only, all flags anchored')


if __name__ == '__main__':
    main()
