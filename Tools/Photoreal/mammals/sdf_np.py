"""the parts of sdf.py that need no OpenVDB (for system Python)"""
import os
s=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'sdf.py')).read().replace('import numpy as np, openvdb as vdb','import numpy as np'); exec(compile(s[:s.index('class Field')],'sdf.py','exec'))
