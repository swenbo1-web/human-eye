"""Isolated fixed-choice tests. One new subpixel blocker, one clean surface."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from make_pairs import prepare, capture, pin


def geometry(case):
    from make_sources import generate
    vertices,triangles=generate(dict(carrier="bow",meshing=816173,origin_m=[0.,0.],
                                     angle=0.,height_m=0.))
    if case["occluder"]:
        # A single triangle between stations 1 and 2. Across y=0 its width
        # is 8 micrometres, roughly .051 of a front pixel in a 100 mm field.
        x=-.002063
        start=len(vertices)
        vertices.extend([(x-.000008,-.0004,.009),(x+.000008,-.0004,.009),(x,.0004,.009)])
        triangles.append((start,start+1,start+2))
    return vertices,triangles


if __name__=="__main__":
    if "--" in sys.argv:
        folder,digest=sys.argv[sys.argv.index("--")+1:]
        capture(Path(folder),digest,generator=Path(__file__).resolve(),build_mesh=geometry)
    else:
        home,binary,installation=(Path(x).resolve() for x in sys.argv[1:])
        prepare(home,binary,installation,cases=dict(clear=dict(occluder=False),blocked=dict(occluder=True)),
                generator=Path(__file__).resolve(),supporting=[pin(HERE/"make_pairs.py")])
