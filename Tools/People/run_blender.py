#!/usr/bin/env python3
"""
Runs headless Blender with the people pipeline's private user dir (MPFB + asset packs live in
Data/Downloads/BlenderUser; the user's own Blender config is never read or written).

    python3 Tools/People/run_blender.py <script.py> [-- script args]
    python3 Tools/People/run_blender.py --gui            # open the GUI with the same private dir
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_people import BLENDER, ROOT, blender_env  # noqa: E402


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "--gui":
        return subprocess.call([BLENDER] + args[1:], env=blender_env(), cwd=ROOT)
    script, rest = args[0], args[1:]
    if rest and rest[0] != "--":
        rest = ["--"] + rest
    cmd = [BLENDER, "-b", "--python-exit-code", "1", "-P", os.path.abspath(script)] + rest
    return subprocess.call(cmd, env=blender_env(), cwd=ROOT)


if __name__ == "__main__":
    sys.exit(main())
