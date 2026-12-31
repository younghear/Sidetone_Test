# -*- coding: utf-8 -*-
"""Run all 14 reproducible test cases and print a compact summary."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = ['case1_audit_text.py', 'case2_merge_verify.py', 'case3_route.py',
         'case4_topology.py', 'case5_jog.py', 'case6_power_flags.py',
         'case7_connectivity.py', 'case8_rules1819.py', 'case9_crossings.py',
         'case10_wire_body.py', 'case11_branch_swap.py', 'case12_lead_cross.py',
         'case13_upstream_place.py', 'case14_straighten.py']

for case in CASES:
    print('=' * 70)
    print('TEST:', case)
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'tests', case)],
                       capture_output=True, text=True, encoding='utf-8')
    print((r.stdout or '').strip())
    if r.stderr:
        print((r.stderr or '').strip(), file=sys.stderr)
    if r.returncode != 0:
        print('FAILED:', case, 'exit', r.returncode)
        raise SystemExit(r.returncode)
print('=' * 70)
print('ALL 14 CASES PASSED')
