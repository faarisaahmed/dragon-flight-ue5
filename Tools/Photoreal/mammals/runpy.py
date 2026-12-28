"""Runs a system-Python GPU job (torch/Metal texture painter) inside a render slot of the queue: runpy.py <python> <script> args..."""
import subprocess,sys
a=sys.argv[sys.argv.index('--')+1:]; e={k:v for k,v in __import__('os').environ.items() if not k.startswith('PYTHON')}; r=subprocess.run(a,env=e); print('DATA runpy',a[1:],r.returncode,flush=True); assert r.returncode==0
