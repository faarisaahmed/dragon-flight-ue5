"""One way to build the small C helpers: the newest SDK can be newer than the linker, so older ones are tried first."""
import os
import subprocess


def build(so, src):
    if os.path.exists(so) and os.path.getmtime(so) >= os.path.getmtime(src):
        return so
    t = so + f".{os.getpid()}"; D = "/Library/Developer/CommandLineTools/SDKs"
    for q in [os.path.join(D, v) for v in sorted(os.listdir(D)) if v.startswith("MacOSX")] + [None]:
        if subprocess.run(["cc", "-O3", "-ffast-math", "-mcpu=apple-m1", "-shared", "-fPIC", *(["-isysroot", q] if q else []), "-o", t, src, "-lm"], capture_output=True).returncode == 0:
            os.replace(t, so); return so
    raise RuntimeError("no SDK builds " + src)
