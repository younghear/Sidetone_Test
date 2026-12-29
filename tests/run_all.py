# -*- coding: utf-8 -*-
"""Run all 7 reproducible test cases and print a compact summary."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES = ['case1_audit_text.py', 'case2_merge_verify.py', 'case3_route.py',
         'case4_topology.py', 'case5_jog.py', 'case6_power_flags.py',
         'case7_connectivity.py']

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
print('ALL 7 CASES PASSED')
