"""Extract a zip archive safely (no absolute paths, no '..', no symlinks).

Usage: python3 -I safe_unzip.py ARCHIVE DEST_DIR
Downloads are untrusted data: nothing inside is ever executed.
"""
import os
import stat
import sys
import zipfile


def safe_extract(archive, dest):
    dest = os.path.realpath(dest)
    os.makedirs(dest, exist_ok=True)
    n = 0
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name = info.filename
            if name.startswith('/') or '..' in name.split('/') or name.startswith('__MACOSX'):
                continue
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                continue
            target = os.path.realpath(os.path.join(dest, name))
            if not target.startswith(dest + os.sep):
                continue
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, 'wb') as out:
                while True:
                    b = src.read(1 << 20)
                    if not b:
                        break
                    out.write(b)
            os.chmod(target, 0o644)
            n += 1
    return n


if __name__ == '__main__':
    print(safe_extract(sys.argv[1], sys.argv[2]), 'files')
