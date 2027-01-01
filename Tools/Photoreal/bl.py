#!/usr/bin/env python3
"""Queue in front of headless Blender (and other heavy jobs), so many workers share one Mac.

    python3 Tools/Photoreal/bl.py script.py [-- script args]        # Blender 4.5 -b, plain config
    python3 Tools/Photoreal/bl.py --people script.py [-- args]      # with the private MPFB/MakeHuman profile
    python3 Tools/Photoreal/bl.py --cpu script.py [-- args]         # Blender without rendering or GPU baking (modelling, export, checks)
    python3 Tools/Photoreal/bl.py --cmd python3 heavy_numpy_job.py  # any other heavy command (> 4 GB or > 1 min); a cpu job
Flags may be combined (--people --cpu).

At most 2 rendering jobs and 3 cpu jobs run at once, one of each on a Mac under 30 GB (flock files, released by the kernel if a job dies). It also waits while the
machine is short of memory or disk, runs at low priority, and keeps the Mac awake only while the job runs.
PR_TIMEOUT (seconds, default 2700) kills a hung job.

Light mode, while the owner uses the Mac for something else: it is on while the file Data/Photoreal/_cache/light exists. Then one job
of any kind runs at a time, in the background, and guard.py stops a job over 10 GB. Only the coordinator switches it.

Another Mac: while the file Data/Photoreal/_cache/remote.json exists, every job is sent to the Mac named there (remote.py): the
files, paths and arguments are the same, it waits in that Mac's queue, and what it wrote is here when it ends.
"""
import fcntl
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BLENDER = "/Applications/Blender.app/Contents/MacOS/Blender"
LOCKS = os.path.join(ROOT, "Data", "Photoreal", "_cache", "slots")
LIGHT = os.path.join(ROOT, "Data", "Photoreal", "_cache", "light")
REMOTE = os.path.join(ROOT, "Data", "Photoreal", "_cache", "remote.json")
SMALL = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") < 30 * 2**30    # a Mac with 24 GB that others use too: two 11 GB jobs beside a third make it swap
SLOTS = {"gpu": 1, "cpu": 1} if SMALL else {"gpu": 2, "cpu": 3}
MIN_FREE = 42 if SMALL else 22   # percent, from memory_pressure
MIN_DISK = 30   # GB on the data volume: swap grows into it, so new jobs wait below this


# what Cycles and Metal print when the chip was reset or its memory was full; macOS itself stops writing gpuEvent reports after about 25 a day
GPU_ERRORS = (b"victim of GPU error", b"Command buffer not completed", b"kIOGPUCommandBufferCallbackError", b"System is out of GPU memory")


def free_pct():
    try:
        out = subprocess.run(["memory_pressure", "-Q"], capture_output=True, text=True, timeout=20).stdout
        return int(re.search(r"free percentage:\s*(\d+)", out).group(1))
    except Exception:  # noqa: BLE001
        return 100


def free_disk():
    return shutil.disk_usage(ROOT).free / 2**30


def lock(name):
    f = open(os.path.join(LOCKS, name), "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def acquire(kind):
    """The lock files of one free slot, or of all slots in light mode (so nothing else runs beside the job)."""
    os.makedirs(LOCKS, exist_ok=True)
    t0, said = time.time(), 0
    while True:
        light = os.path.exists(LIGHT)
        if free_pct() >= (40 if light else MIN_FREE) and free_disk() >= MIN_DISK:
            if light:
                got = [lock(f"{k}{i}") for k in SLOTS for i in range(SLOTS[k])]
                if all(got):
                    return got, time.time() - t0
                for f in filter(None, got):
                    f.close()
            else:
                for i in range(SLOTS[kind]):
                    f = lock(f"{kind}{i}")
                    if f:
                        return [f], time.time() - t0
        if time.time() - said > 60:
            said = time.time()
            print(f"[bl] waiting for a {kind} slot ({int(said - t0)} s)" + ("; light mode: one job at a time" if light else ""), flush=True)
        time.sleep(2 + random.random() * 2)


def gpu_resets(since):
    """When macOS reset the graphics chip since then (any program can cause it, and every picture being drawn at that moment suffers)"""
    d = "/Library/Logs/DiagnosticReports"
    try:
        q = sorted(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d) if f.startswith("gpuEvent"))
    except OSError:
        return []
    return [time.strftime("%H:%M:%S", time.localtime(x)) for x in q if x >= since]


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if os.path.exists(REMOTE):
        import remote
        return remote.run(a)
    env, kind, people = dict(os.environ), "gpu", False
    while a and a[0] in ("--cpu", "--people"):
        kind, people = ("cpu", people) if a[0] == "--cpu" else (kind, True)
        a = a[1:]
    if a[0] == "--cmd":
        cmd, kind = a[1:], "cpu"
    else:
        if people:
            sys.path.insert(0, os.path.join(ROOT, "Tools", "People"))
            from fetch_people import blender_env
            env = blender_env()
        script, rest = os.path.abspath(a[0]), a[1:]
        if rest and rest[0] != "--":
            rest = ["--"] + rest
        env["PYTHONPATH"] = os.path.join(ROOT, "Tools", "Photoreal")
        cmd = [BLENDER, "-b", "--python-use-system-env", "--python-exit-code", "1", "-P", script] + rest
    slot, waited = acquire(kind)
    t, light = time.time(), os.path.exists(LIGHT)
    if light:
        print("[bl] light mode (the owner is using the Mac): keep each job under 10 GB; leave bigger ones for later", flush=True)
    low = ["taskpolicy", "-b", "nice", "-n", "15"] if light else ["nice", "-n", "8"]
    job = subprocess.Popen(low + ["caffeinate", "-i"] + cmd, env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    late = []
    clock = threading.Timer(int(os.environ.get("PR_TIMEOUT", "2700")) * (3 if light else 1), lambda: (late.append(1), job.kill()))
    clock.daemon = True
    clock.start()
    bad = 0
    for line in job.stdout:
        bad += any(w in line for w in GPU_ERRORS)
        sys.stdout.buffer.write(line)
        sys.stdout.buffer.flush()
    r = job.wait()
    clock.cancel()
    if late:
        print("[bl] TIMEOUT: job killed", flush=True)
        r = 124
    for f in slot:
        f.close()
    if r in (-9, -15, 137, 143):
        print("[bl] the job was stopped from outside, most likely by guard.py for using too much memory: split it into smaller parts", flush=True)
    hit = gpu_resets(t) if kind == "gpu" else []
    if hit or bad:
        why = ([f"{bad} error lines in this job's own output"] if bad else []) + (["reset at " + ", ".join(hit[:6])] if hit else [])
        print("[bl] WARNING: the graphics chip failed while this job ran (" + "; ".join(why) + "). Its pictures or baked maps may be pale, half erased, black or without "
              "some objects, also with exit 0: look at each one, and run the job again before you judge or keep it", flush=True)
    print(f"[bl] exit {r}  waited {waited:.0f} s  ran {time.time() - t:.0f} s", flush=True)
    return r


if __name__ == "__main__":
    sys.exit(main())
