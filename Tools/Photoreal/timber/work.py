"""Builds several timber houses while holding one queue slot: bl.py --cmd python3 work.py name ... (each in its own process, so that one failure stops nothing).
Names added to <TB_OUT>/more.txt while the job waits are built too, by whichever job comes to them first."""
import fcntl
import os
import subprocess
import sys
H = os.path.dirname(os.path.abspath(__file__))
MORE = os.path.join(os.environ.get("TB_OUT", H), "more.txt")


def more():
    if not os.path.exists(MORE):
        return None
    with open(MORE, "r+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        q = f.read().split()
        f.seek(0); f.truncate(); f.write(" ".join(q[1:]))
    return q[0] if q else None


todo = sys.argv[1:]
while todo or (n := more()):
    n = todo.pop(0) if todo else n
    r = subprocess.run([sys.executable, os.path.join(H, "timber.py"), n], capture_output=True, text=True)
    print(r.stdout[-1500:], r.stderr[-1500:], flush=True)
