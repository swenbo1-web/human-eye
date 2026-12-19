"""Produce new development captures. No input model or prior case is loaded."""
from pathlib import Path
import math
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_assisted_inspection_115"))
from make_cases import capture, prepare, pin


def geometry(case):
    from make_sources import generate
    vertices, triangles = generate(dict(carrier="plane", meshing=3188721, origin_m=[0.,0.],
                                        angle=0., height_m=0.))
    if case["step"]:
        # Five known samples span x=+/-8.462 mm for the centre control.
        # Arrange a narrow triangle along a side ray through x=2.135 mm
        # of z=x/8. Its front projection is OUTSIDE the measured line.
        target = .002134717
        delta = .024 * case["step"]
        x = target if case["front"] else target + math.tan(math.radians(30))*delta
        z = target/8 + delta
        w = .0000008
        start = len(vertices)
        vertices.extend([(x-w,-.0006,z), (x+w,-.0006,z), (x,.0006,z)])
        triangles.append((start,start+1,start+2))
    return vertices, triangles


if __name__ == "__main__":
    if "--" in sys.argv:
        folder, digest = sys.argv[sys.argv.index("--")+1:]
        capture(Path(folder), digest, generator=Path(__file__).resolve(), build_mesh=geometry)
    else:
        home, binary, install = map(lambda x: Path(x).resolve(), sys.argv[1:])
        prepare(home, binary, install, cases={
            "clear": dict(step=0,front=False),
            "near": dict(step=1,front=False),
            "behind": dict(step=-1,front=False),
            "front": dict(step=1,front=True)
        }, generator=Path(__file__).resolve(), supporting=[pin(HERE.parent/
                    "m4_assisted_inspection_115"/"make_cases.py")])
