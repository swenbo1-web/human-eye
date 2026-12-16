"""Entirely new input for a five-station ambiguity test. No historical assets."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

SHAPES = ("current", "target", "low", "remote", "decoy")
CASES = {"current": ("current", None), "first": ("current", "target"),
         "second": ("current", "low"), "distant": ("current", "remote"),
         "stale_scope": ("current", "target"), "wrong_current": ("decoy", "low"),
         "skip": ("current", "low")}


def graph(kind):
    import host_geometry as hg
    pts, faces = hg.graph(0.)
    answer = []
    for xp, yp, zp in pts:
        x, y = 1000*xp, 1000*yp
        base = .34*max(0., 1.-((x-.73)/8.8)**2-((y+.54)/7.05)**2)**2
        local = .046875*max(0., 1.-((x-.5)/3.)**2-((y-3.55)/1.75)**2)**2
        outside = .25*max(0., 1.-((x-34.)/3.)**2-((y-1.)/5.)**2)**2
        amount = {"current": 0., "target": base+local, "low": base-local,
                  "remote": base+local+outside, "decoy": .42*base}[kind]
        answer.append((xp, yp, zp+amount*.001))
    return answer, faces


if __name__ == "__main__":
    import bpy
    import host_geometry as hg
    if bpy.data.filepath:
        raise RuntimeError("requires empty factory process")
    path, seal = sys.argv[sys.argv.index("--")+1:]
    hg.factory.graph = graph
    hg.factory.FIXTURES = {s: s for s in SHAPES}
    hg.factory.main(Path(path), seal)
