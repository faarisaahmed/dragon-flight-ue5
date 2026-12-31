#!/usr/bin/env python3
"""Keeps the art pass from eating the Mac's memory and, through swap, its disk.

    python3 Tools/Photoreal/guard.py [--dry]      # runs until stopped; one line per event

Looks every 8 s at the memory footprint (swapped and compressed memory included) of this art pass's own headless jobs:
  - more than MAX_GB in one job: that job is stopped (a sane job needs 2-10 GB);
  - less than LOW_GB free on the data volume: the biggest job over LOW_JOB_GB is stopped, otherwise a warning.
In light mode (the file Data/Photoreal/_cache/light exists, see bl.py) the limit for one job is LIGHT_GB.
Own jobs are python or `Blender -b` processes with Photoreal in the command or working folder, or run from the folder in
PR_SCRATCH. Nothing else is ever touched.
"""
import os
import re
import shutil
import signal
import subprocess
import sys
import time

MAX_GB, LIGHT_GB, LOW_GB, LOW_JOB_GB = (24 if os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") > 30 * 2**30 else 19), 10, 20, 10
LIGHT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "Data", "Photoreal", "_cache", "light")
SCRATCH = os.environ.get("PR_SCRATCH", "")
DRY = "--dry" in sys.argv
UNIT = {"B": 1 / 2**30, "K": 1 / 2**20, "M": 1 / 1024, "G": 1.0, "T": 1024.0}


def sh(*a):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=30).stdout
    except Exception:  # noqa: BLE001
        return ""


def big(floor):
    """[(GB, pid)] of all processes over the floor, largest first"""
    out = []
    for m in re.finditer(r"^\s*(\d+)\s+([\d.]+)([BKMGT])", sh("top", "-l", "1", "-o", "mem", "-n", "40", "-stats", "pid,mem"), re.M):
        gb = float(m.group(2)) * UNIT[m.group(3)]
        if gb >= floor:
            out.append((gb, int(m.group(1))))
    return sorted(out, reverse=True)


def own(pid):
    cmd = sh("ps", "-o", "command=", "-p", str(pid)).strip()
    if pid == os.getpid() or not cmd:
        return None
    exe = cmd.split(" -", 1)[0].lower()
    if not ("python" in exe or ("blender" in exe and " -b " in cmd + " ")):
        return None
    cwd = sh("lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn")
    where = cmd + "\n" + cwd
    return cmd if "dragon-flight-ue5/Tools/Photoreal" in where or "dragon-flight-ue5/Data/Photoreal" in where or "Tools/Photoreal/" in cmd \
        or (SCRATCH and SCRATCH in where) else None


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def stop(pid, gb, cmd, why):
    say(f"STOP pid {pid} {gb:.0f} GB ({why}): {cmd[:160]}")
    if DRY:
        return
    for s in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, s)
        except ProcessLookupError:
            return
        time.sleep(4)


def main():
    say(f"guard on: {MAX_GB} GB a job, {LOW_GB} GB of disk")
    warned, was = 0, False
    while True:
        light = os.path.exists(LIGHT)
        top_gb = LIGHT_GB if light else MAX_GB
        if light != was:
            was = light
            say(f"light mode {'on' if light else 'off'}: {top_gb} GB a job")
        free = shutil.disk_usage("/System/Volumes/Data").free / 2**30
        low = free < LOW_GB
        for gb, pid in big(min(LOW_JOB_GB, top_gb) if low else top_gb):
            cmd = own(pid)
            if cmd:
                stop(pid, gb, cmd, f"disk {free:.0f} GB free" if low else f"over {top_gb} GB")
                if low:
                    break
        if low and time.time() - warned > 300:
            warned = time.time()
            say(f"WARNING only {free:.1f} GB free")
        time.sleep(8)


if __name__ == "__main__":
    main()
