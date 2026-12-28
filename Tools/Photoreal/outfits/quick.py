import sys, numpy as np
sys.path.insert(0, __import__("os").path.dirname(__file__))
from rast import look
z = np.load(sys.argv[1]); v = [float(a) for a in sys.argv[3].split(",")] if len(sys.argv) > 3 else (-20, 90, 200)
c = [float(a) for a in sys.argv[4].split(",")] if len(sys.argv) > 4 else (0, -.03, .88, 1.9)
look([(z[f"x{i}"], z[f"f{i}"]) for i in range(len(z["names"]))], sys.argv[2], v, c[:3], c[3])
