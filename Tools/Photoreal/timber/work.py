"""Builds several timber houses while holding one queue slot: bl.py --cmd python3 work.py name ... (each in its own process, so that one failure stops nothing)"""
import os
import subprocess
import sys
H = os.path.dirname(os.path.abspath(__file__))
for n in sys.argv[1:]:
    r = subprocess.run([sys.executable, os.path.join(H, "timber.py"), n], capture_output=True, text=True)
    print(r.stdout[-1500:], r.stderr[-1500:], flush=True)
