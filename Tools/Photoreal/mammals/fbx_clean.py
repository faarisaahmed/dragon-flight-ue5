"""Takes the folders of the machine that wrote them out of finished FBX files: fbx_clean.py file.fbx ...   (plain Python, no Blender)
The same cleaning as at the end of fbx_out.py, for files whose own exporter does not do it. Every absolute folder before a file name becomes "././" of the same length (the format counts bytes),
so nothing else in the file moves: points, normals, weights, bones and the relative texture names are the same bytes as before."""
import re
import sys

PAT = re.compile(rb"/(?:Users|private|home|tmp|var)/(?:[A-Za-z0-9 _.+-]+/)+")


def clean(b):
    def dots(m):
        q = m.group(0); i = q.find(b"Data/Photoreal/"); k = len(q) if i < 0 else i; return b"./" * (k // 2) + b"/" * (k % 2) + q[k:]
    return PAT.sub(dots, b)


if __name__ == "__main__":
    for f in sys.argv[1:]:
        a = open(f, "rb").read(); b = clean(a); assert len(a) == len(b) and not PAT.search(b); n = len(PAT.findall(a))
        if n:
            open(f, "wb").write(b)
        print(f.split("/")[-1], "folders taken out:", n)
