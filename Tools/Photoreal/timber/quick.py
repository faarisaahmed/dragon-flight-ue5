"""Fast CPU pictures, no Blender, no GPU slot: python3 quick.py out.jpg [--cols 2] [--w 900] name[:ex,ey,ez,tx,ty,tz,lens] ...  (z in the file's own frame, ground at .35)
Files come from _tb_try first, then Village. Magenta: a face seen from behind."""
import os
import sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "lib"))
s = open(os.path.join(HERE, "lib", "quick.py")).read().replace('("_st_try", "Village")', '("_tb_try", "Village")').replace('"float" in name else 0.0', '"float" in name else .35').replace("def tex(path, size=1024)", "def tex(path, size=2048)")
__file__ = os.path.join(HERE, "lib", "quick.py")
exec(compile(s, os.path.join(HERE, "lib", "quick.py"), "exec"))
