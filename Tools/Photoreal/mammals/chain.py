"""Runs several of this folder's scripts in one Blender session (one queue slot): chain.py -- a.py [args] ++ b.py [args] ..."""
import sys,os,runpy,traceback,time
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[HERE,os.path.join(HERE,'..')]; a=sys.argv[sys.argv.index('--')+1:]; jobs=[[]]
for x in a:
    if x=='++': jobs.append([])
    else: jobs[-1].append(x)
for j in jobs:
    p=j[0] if os.path.isabs(j[0]) else os.path.join(HERE,j[0]); sys.argv=['blender','--']+j[1:]; t=time.time(); print('CHAIN start',j[0],flush=True)
    try: runpy.run_path(p,run_name='__main__')
    except SystemExit as e: print('CHAIN exit',e)
    except Exception: traceback.print_exc(); print('CHAIN FAILED',j[0],flush=True); break
    print('CHAIN done %s %.0fs'%(j[0],time.time()-t),flush=True)
