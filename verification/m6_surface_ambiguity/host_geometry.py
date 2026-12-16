"""Factory-only, freshly generated surfaces. Run through host_lab.py."""
import math
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_surface_numbers_115"))
import generate as factory

# Current, stronger recovery, compatible weaker recovery, contrary recovery
# and a different current used solely to test mismatched source identity.
STATES = dict(current=0., target=.93, shallow=.61, opposite=-.93, decoy=.17)
_base = factory.graph


def graph(peak):
    verts, faces = _base((0., 0.))
    for k, (xm, ym, _) in enumerate(verts):
        x, y = xm*1e3, ym*1e3
        height = .031*x-.049*y+.08*math.cos(x/3.7+y/4.1)+.001*x*y-.0006*y*y
        r2 = ((x-.73)/8.8)**2 + ((y+.54)/7.05)**2
        motion = peak*max(0., 1.-r2)**2
        if peak and abs(motion) <= .019 and r2 < 2.25:
            motion = -math.copysign(.0075, peak)
        verts[k] = (xm, ym, (height+motion)*.001)
    return verts, faces


if __name__ == "__main__":
    import bpy
    if bpy.data.filepath:
        raise RuntimeError("use factory startup only")
    directory, key = sys.argv[sys.argv.index("--")+1:]
    factory.graph = graph
    factory.FIXTURES = STATES
    factory.main(Path(directory), key)
