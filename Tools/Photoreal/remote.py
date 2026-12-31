#!/usr/bin/env python3
"""Runs the queue's jobs (bl.py) on another Mac, with the same files at the same paths on both.

bl.py calls run() when Data/Photoreal/_cache/remote.json exists, so nobody has to call this by hand:
changed files go over, the job runs there in that Mac's own queue, its output shows here, the results come back.

    python3 Tools/Photoreal/remote.py status             # what differs, what is still to be copied
    python3 Tools/Photoreal/remote.py push [--later]     # send changes; --later: also the folders put off, one by one
    python3 Tools/Photoreal/remote.py pull               # fetch results
    python3 Tools/Photoreal/remote.py get PATH...        # fetch a big work file that was left on the other Mac
    python3 Tools/Photoreal/remote.py adopt PREFIX...    # count files that are already the same on both as copied

remote.json: host (ssh name), roots (absolute folders kept the same), skip and later (absolute path prefixes),
baseline (names of environment variables that are not passed on),
zip (false on a fast cable), hold (true: jobs wait), needs (which folders a job waits for, see missing()).
Each side keeps a list of (size, time) per file as of the last copy; what differs from it has changed there since.
"""
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
C = os.path.join(ROOT, "Data", "Photoreal", "_cache")
CONF, WORK = os.environ.get("PR_REMOTE") or os.path.join(C, "remote.json"), os.path.join(C, "remote")
STATE = os.path.join(WORK, "state.json")
NODIR = {".git", "__pycache__", "Binaries", "Intermediate", "DerivedDataCache", "Saved", "Staging"}
NOEND = (".tmp", ".part", ".blend@", ".blend1", ".pyc", ".DS_Store")
BATCH, BIG = 100 << 20, 150 << 20
SECRET = re.compile(r"KEY|TOKEN|SECRET|PASS|AUTH|CLAUDE|ANTHROPIC|SSH|COOKIE|CRED", re.I)
SSH = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]
TAR = ["tar", "--no-xattrs", "--no-mac-metadata", "--no-acls", "--no-fflags"]


class Away(Exception):
    """the other Mac does not answer"""


def conf():
    with open(CONF) as f:
        return json.load(f)


def load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(s, path=STATE):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t = f"{path}.{os.getpid()}.tmp"
    with open(t, "w") as f:
        json.dump(s, f)
    os.replace(t, path)


def under(p, pre):
    return any(p == q or p.startswith(q + "/") for q in pre)


def walk(tops, off):
    """{path: [size, mtime_ns]} of all files and links; folders end in / and count only as existing"""
    out, todo = {}, [t for t in tops if os.path.isdir(t)]
    off = set(off) | {WORK, CONF, os.path.join(C, "remote.json"), os.path.join(C, "slots"), os.path.join(C, "light")}
    while todo:
        d = todo.pop()
        try:
            es = list(os.scandir(d))
        except (FileNotFoundError, PermissionError):
            continue
        for e in es:
            if e.path in off:
                continue
            if e.is_dir(follow_symlinks=False):
                if e.name not in NODIR:
                    todo.append(e.path)
                    out[e.path + "/"] = [0, 0]
            elif not e.name.endswith(NOEND):
                try:
                    s = e.stat(follow_symlinks=False)
                    out[e.path] = [s.st_size, s.st_mtime_ns]
                except FileNotFoundError:
                    pass
    return out


def diff(now, was, off):
    new = [p for p, v in now.items() if was.get(p) != v]
    gone = [p for p in was if p not in now and not under(p.rstrip("/"), off)]
    return new, gone


def inside(p, roots):
    return os.path.isabs(p) and ".." not in p.split("/") and under(p, roots)


def pack(paths, out, zip_=True):
    """a tar of the paths, written to the open file or pipe `out`; zipped for a slow line"""
    with tempfile.NamedTemporaryFile("w", suffix=".lst") as f:
        f.write("".join(p.lstrip("/") + "\0" for p in paths))
        f.flush()
        return subprocess.run(TAR + (["-z", "--options", "gzip:compression-level=1"] if zip_ else []) + ["-C", "/", "-cf", "-", "--null", "-T", f.name], stdout=out, stderr=subprocess.DEVNULL).returncode


def unpack(src, roots, keep=lambda p: False):
    """Unpack beside the real place, then move file by file, so that nobody ever reads half a file. -> {path: [size, mtime_ns]}"""
    os.makedirs(WORK, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="in_", dir=WORK)
    got = {}
    try:
        rc = subprocess.run(TAR[:1] + ["-xpf", "-", "-C", tmp], stdin=src).returncode
        if rc:
            raise RuntimeError(f"the copy broke off (tar {rc})")
        for d, ds, fs in os.walk(tmp):
            for n in fs + [x for x in ds if os.path.islink(os.path.join(d, x))]:
                a = os.path.join(d, n)
                p = "/" + os.path.relpath(a, tmp)
                if not inside(p, roots) or keep(p):
                    continue
                os.makedirs(os.path.dirname(p), exist_ok=True)
                os.replace(a, p)
                s = os.lstat(p)
                got[p] = [s.st_size, s.st_mtime_ns]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return got


# ------------------------------------------------------------------------------------------------ on the other Mac

def there(cmd, arg):
    if cmd == "_prep":                                            # folders to make, files to remove
        j, s = json.load(sys.stdin), load()
        for p in j["mk"]:
            if inside(p.rstrip("/"), arg["roots"]):
                os.makedirs(p, exist_ok=True)
                s[p] = [0, 0]
        for p in sorted(j["rm"], reverse=True):
            if inside(p.rstrip("/"), arg["roots"]):
                try:
                    os.rmdir(p) if p.endswith("/") else os.remove(p)
                except OSError:
                    pass
            s.pop(p, None)
        save(s)
    elif cmd == "_recv":
        got = unpack(sys.stdin.buffer, arg["roots"])
        save({**load(), **got})
        json.dump({p: v[0] for p, v in got.items()}, sys.stdout)
    elif cmd == "_diff":
        busy = set()                                              # files another job is still writing
        for m in re.finditer(r"^a([wu])\n(?:.*\n)*?n(/.*)$", subprocess.run(["lsof", "-a", "-u", str(os.getuid()), "-c", "Blender", "-c", "python", "-c", "bash", "-Fan"], capture_output=True, text=True).stdout, re.M):
            busy.add(m[2])
        now, s = walk(arg["roots"], arg["off"]), load()
        new, gone = diff(now, s, arg["off"])
        json.dump(dict(new={p: now[p] for p in new if p not in busy and not p.endswith("/")}, gone=[p for p in gone if not p.endswith("/")]), sys.stdout)
    elif cmd == "_send":
        return pack(json.load(sys.stdin), sys.stdout.buffer, arg.get("zip", True))
    elif cmd == "_ack":                                           # these are now the same on both
        j, s = json.load(sys.stdin), load()
        s.update(j["new"])
        for p in j["gone"]:
            s.pop(p, None)
        save(s)
    elif cmd == "_sums":
        out = {}
        for p, n in json.load(sys.stdin).items():
            if inside(p, arg["roots"]) and os.path.isfile(p) and os.path.getsize(p) == n:
                out[p] = [digest(p), os.stat(p).st_mtime_ns]
        json.dump(out, sys.stdout)
    elif cmd == "_start":
        j = json.load(sys.stdin)
        d = os.path.join(WORK, "jobs", j["id"])
        if os.path.isdir(d):                                      # asked twice because the first answer got lost
            return 0
        os.makedirs(d)
        save(j, os.path.join(d, "job.json"))
        subprocess.Popen([sys.executable, os.path.abspath(__file__), "_job", j["id"]], stdin=subprocess.DEVNULL,
                         stdout=open(os.path.join(d, "log"), "wb"), stderr=subprocess.STDOUT, start_new_session=True)
    elif cmd == "_follow":                                        # the job's output from a byte on, until it ends
        d, at = os.path.join(WORK, "jobs", arg["id"]), arg["at"]
        with open(os.path.join(d, "log"), "rb") as f:
            f.seek(at)
            while True:
                end = os.path.exists(os.path.join(d, "exit"))
                b = f.read()
                if b:
                    sys.stdout.buffer.write(b)
                    sys.stdout.buffer.flush()
                elif end:
                    break
                else:
                    time.sleep(.5)
        print("@@exit " + open(os.path.join(d, "exit")).read(), file=sys.stderr)
    elif cmd == "_kill":
        try:
            os.killpg(int(open(os.path.join(WORK, "jobs", arg["id"], "pid")).read()), signal.SIGTERM)
        except (OSError, ValueError):
            pass
    return 0


def job(i):
    """The detached parent of one job on the other Mac."""
    d = os.path.join(WORK, "jobs", i)
    with open(os.path.join(d, "job.json")) as f:
        j = json.load(f)
    home = os.path.expanduser("~")
    env = dict(HOME=home, USER=os.environ.get("USER", ""), LOGNAME=os.environ.get("LOGNAME", ""), LANG="en_US.UTF-8", TMPDIR=os.environ.get("TMPDIR", "/tmp"),
               PATH=":".join([os.path.dirname(sys.executable), "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]), **j["env"])
    os.makedirs(j["cwd"], exist_ok=True)
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, "Tools", "Photoreal", "bl.py")] + j["argv"], cwd=j["cwd"], env=env, start_new_session=True)
    with open(os.path.join(d, "pid"), "w") as f:
        f.write(str(p.pid))
    rc = p.wait()
    with open(os.path.join(d, "exit.tmp"), "w") as f:
        f.write(str(rc if rc >= 0 else 128 - rc))
    os.replace(os.path.join(d, "exit.tmp"), os.path.join(d, "exit"))


# ------------------------------------------------------------------------------------------------ here

def digest(p):
    import hashlib
    h = hashlib.sha1()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def far(c, cmd, arg=None, **kw):
    a = json.dumps(arg or {}).encode().hex()
    py = os.path.join(os.path.expanduser("~"), ".pyenv", "versions", "3.10.13", "bin", "python3")
    return subprocess.Popen(SSH + [c["host"], f"{py} {os.path.join(ROOT, 'Tools', 'Photoreal', 'remote.py')} {cmd} {a}"], **kw)


def ask(c, cmd, arg=None, send=None):
    p = far(c, cmd, arg, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    out = p.communicate(json.dumps(send).encode() if send is not None else b"")[0]
    if p.returncode == 255:
        raise Away
    if p.returncode:
        raise RuntimeError(f"{cmd} failed there ({p.returncode})")
    return json.loads(out) if out else None


class lock:
    def __enter__(self):
        os.makedirs(WORK, exist_ok=True)
        self.f = open(os.path.join(WORK, "lock"), "a+")
        fcntl.flock(self.f, fcntl.LOCK_EX)

    def __exit__(self, *a):
        self.f.close()


def far_arg(c):
    return dict(roots=c["roots"], off=c["skip"] + c["later"])


def send(c, now, new):
    """Copy files over in parts; the lock is free between parts, so that a waiting job gets its turn."""
    part, size, done = [], 0, 0
    todo = sorted((p for p in new if not p.endswith("/")), key=lambda p: now[p][0])
    for k, p in enumerate(todo):
        part.append(p)
        size += now[p][0]
        if size < BATCH and k < len(todo) - 1 and len(part) < 4000:
            continue
        with lock():
            q = far(c, "_recv", far_arg(c), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            try:
                pack(part, q.stdin, c.get("zip", True))
            except BrokenPipeError:
                pass
            out = q.communicate()[0]
            if q.returncode == 255:
                raise Away
            if q.returncode:
                raise RuntimeError(f"the copy failed ({q.returncode})")
            got, s = json.loads(out), load()
            for x in part:
                if got.get(x) == now[x][0]:
                    s[x] = now[x]
                    done += now[x][0]
            save(s)
        part, size = [], 0
        time.sleep(.5)                                            # whoever waits for the lock gets it now
    return done


def push(c, tops=None, quiet=False):
    t, off = time.time(), c["skip"] + ([] if tops else c["later"])
    now = walk(tops or c["roots"], off)
    was = load()
    new, gone = diff(now, was, off) if not tops else ([p for p in now if was.get(p) != now[p]], [])
    if len(gone) > 3000:
        print(f"[remote] {len(gone)} files are gone here; not removing that many there", flush=True)
        gone = []
    mk = [p for p in new if p.endswith("/")]
    if mk or gone:
        with lock():
            ask(c, "_prep", far_arg(c), dict(mk=mk, rm=gone))
            s = load()
            s.update({p: [0, 0] for p in mk})
            for p in gone:
                s.pop(p, None)
            save(s)
    n = send(c, now, new)
    if n and not quiet:
        print(f"[remote] sent {len(new) - len(mk)} files, {n / 1e6:.0f} MB, {time.time() - t:.0f} s", flush=True)


def later(c):
    """The folders that were put off, one by one; each is part of the normal copy as soon as it is there."""
    while c["later"]:
        p = c["later"][0]
        if os.path.isdir(p):
            push(c, [p])
        elif os.path.isfile(p):
            s = os.stat(p)
            send(c, {p: [s.st_size, s.st_mtime_ns]}, [p])
        with lock():
            c = conf()
            c["later"] = [x for x in c["later"] if x != p]
            save(c, CONF)
        print(f"[remote] there: {p}  ({len(c['later'])} to go)", flush=True)


def fetch(c, new, gone, keep=lambda p: False):
    """Bring files here (call with the lock held)."""
    paths = sorted(new, key=lambda p: new[p][0])
    while paths:
        part, size = [], 0
        while paths and (size < BATCH or not part) and len(part) < 4000:
            size += new[paths[0]][0]
            part.append(paths.pop(0))
        q = far(c, "_send", dict(zip=c.get("zip", True)), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        q.stdin.write(json.dumps(part).encode())
        q.stdin.close()
        try:
            got = unpack(q.stdout, c["roots"], keep)
        except RuntimeError:
            if q.wait() == 255:
                raise Away from None
            raise
        q.wait()
        save({**load(), **got})
        ask(c, "_ack", None, dict(new={p: new[p] for p in part}, gone=[]))
    if gone:
        s = load()
        for p in gone:
            if inside(p, c["roots"]) and os.path.lexists(p) and s.get(p) == [os.lstat(p).st_size, os.lstat(p).st_mtime_ns]:
                os.remove(p)
            s.pop(p, None)
        save(s)
        ask(c, "_ack", None, dict(new={}, gone=gone))


def pull(c, quiet=False):
    t = time.time()
    with lock():
        d, s = ask(c, "_diff", far_arg(c)), load()
        new, gone = d["new"], d["gone"]
        if len(gone) > 1000:
            print(f"[remote] the job removed {len(gone)} files there; not removing that many here", flush=True)
            gone = []
        work = [C, *c["roots"][1:]]
        big = {p: v for p, v in new.items() if v[0] > BIG and under(p, work)}
        for p, v in big.items():
            print(f"[remote] left there, {v[0] / 1e6:.0f} MB: {p}  (fetch it, if you need it here, with: remote.py get PATH)", flush=True)
        if big:
            ask(c, "_ack", None, dict(new=big, gone=[]))
        new = {p: v for p, v in new.items() if p not in big}

        def newer_here(p):                                        # changed on both sides: the later one stays
            try:
                a = os.lstat(p)
            except FileNotFoundError:
                return False
            return s.get(p) != [a.st_size, a.st_mtime_ns] and a.st_mtime_ns > new[p][1]
        fetch(c, new, gone, newer_here)
    n = sum(v[0] for v in new.values())
    if (new or gone) and not quiet:
        print(f"[remote] fetched {len(new)} files, {n / 1e6:.0f} MB, {time.time() - t:.0f} s", flush=True)


def patient(f, *a, hours=24):
    """Do it, and go on trying while the other Mac does not answer."""
    t0, said = time.time(), 0
    while True:
        try:
            return f(*a)
        except Away:
            if time.time() - t0 > hours * 3600:
                raise SystemExit("[remote] the other Mac has not answered for too long; stopped") from None
            if time.time() - said > 300:
                said = time.time()
                print("[remote] the other Mac does not answer; trying again", flush=True)
            time.sleep(15)


def missing(c, argv):
    """The folders this job may need that are not over there yet: remote.json `needs` is [[pattern for the command, [folders]]...]"""
    for pat, pre in c.get("needs", []):
        if re.search(pat, " ".join(argv)):
            return [p for p in pre if p in c["later"]]
    return []


def run(argv):
    c, said = conf(), 0
    print('[remote] heavy jobs run on another Mac now; see "Heavy jobs run on another Mac" in Tools/Photoreal/README.md', flush=True)
    while c.get("hold") or missing(c, argv):
        if time.time() - said > 600:
            said = time.time()
            print("[remote] waiting: the files this job needs are still being copied there; it starts by itself", flush=True)
        time.sleep(20)
        c = conf()
    for _ in range(6):
        rc, tail = once(c, argv)
        c = conf()
        late = {q for p in re.findall(r"(/[^'\"\n:]+)", tail) for q in c["later"] if under(os.path.normpath(p), [q])} if rc not in (0, 143) else set()
        if not late:
            break
        print("[remote] it missed a file that is still being copied there; it runs again by itself when these are there: " + ", ".join(sorted(late)), flush=True)
        while late & set(c["later"]):
            time.sleep(20)
            c = conf()
    return rc


def once(c, argv):
    """Send, run, follow, fetch. -> exit code, the last output"""
    patient(push, c)
    cwd = os.getcwd()
    i = time.strftime("%m%d_%H%M%S_") + uuid.uuid4().hex[:6]
    env = {k: v for k, v in os.environ.items() if k not in c["baseline"] and not SECRET.search(k)}
    patient(ask, c, "_start", None, dict(id=i, cwd=cwd if inside(cwd, c["roots"]) else ROOT, argv=argv, env=env))

    def stop(*_):
        try:
            far(c, "_kill", dict(id=i)).wait(timeout=20)
        finally:
            os._exit(143)
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, stop)
    at, rc, t0, tail = 0, None, time.time(), b""
    while rc is None:
        with tempfile.TemporaryFile() as err:
            p = far(c, "_follow", dict(id=i, at=at), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err)
            while b := p.stdout.read1(65536):
                at += len(b)
                t0, tail = time.time(), (tail + b)[-20000:]
                sys.stdout.buffer.write(b)
                sys.stdout.buffer.flush()
            p.wait()
            err.seek(0)
            m = re.search(rb"@@exit (\d+)", err.read())
        if m:
            rc = int(m[1])
        elif time.time() - t0 > 24 * 3600:
            print("[remote] lost the job: the other Mac has not answered for a day", flush=True)
            return 75, ""
        else:
            time.sleep(5)
    patient(pull, c)
    return rc, tail.decode("utf-8", "replace")


def adopt(c, pre):
    now = {p: v for p, v in walk(pre, c["skip"]).items() if not p.endswith("/") and not os.path.islink(p)}
    s = load()
    now = {p: v for p, v in now.items() if s.get(p) != v}
    same = ask(c, "_sums", far_arg(c), {p: v[0] for p, v in now.items()})
    ok = {p: v for p, v in same.items() if digest(p) == v[0]}
    with lock():
        ask(c, "_ack", None, dict(new={p: [now[p][0], v[1]] for p, v in ok.items()}, gone=[]))
        save({**load(), **{p: now[p] for p in ok}})
    print(f"[remote] {len(ok)} of {len(now)} files, {sum(now[p][0] for p in ok) / 1e6:.0f} of {sum(v[0] for v in now.values()) / 1e6:.0f} MB, were the same already")


def status(c):
    now, s = walk(c["roots"], c["skip"] + c["later"]), load()
    new, gone = diff(now, s, c["skip"] + c["later"])
    print(f"to send: {len(new)} files, {sum(now[p][0] for p in new) / 1e6:.0f} MB; removed here: {len(gone)}")
    for p in c["later"]:
        w = walk([p], c["skip"]) if os.path.isdir(p) else {p: [os.path.getsize(p), 0]} if os.path.exists(p) else {}
        used = any(p in pre for _, pre in c.get("needs", []))
        print(f"  {'still to copy' if used else 'comes last, no present job waits for it'}: {p}  {sum(v[0] for q, v in w.items() if s.get(q) != v) / 1e6:.0f} MB")
    if not any(p in pre for p in c["later"] for _, pre in c.get("needs", [])):
        print("everything the present jobs need is there")


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    if a[0] == "_job":
        return job(a[1])
    if a[0].startswith("_"):
        return there(a[0], json.loads(bytes.fromhex(a[1])))
    c = conf()
    if a[0] == "push":
        patient(push, c, hours=12)
        if "--later" in a:
            patient(later, c, hours=12)
    elif a[0] == "pull":
        pull(c)
    elif a[0] == "get":
        with lock():
            fetch(c, {os.path.abspath(p): [0, 0] for p in a[1:]}, [])
    elif a[0] == "adopt":
        adopt(c, [os.path.abspath(p) for p in a[1:]])
    elif a[0] == "status":
        status(c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
