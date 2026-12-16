"""Run inside a factory, background Blender. Generate only new analytic graphs."""
import hashlib
import json
import math
from pathlib import Path
import sys
from types import ModuleType

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m4_m6_current_point_113"))
import make_sources as fixture


def graph(spec):
    """All distances in the formula are in mm. The delivered coordinates are metres."""
    height, blocker = spec
    vertices, faces = [], []
    for j in range(57):
        for i in range(63):
            x = -44.2 + 88.4*i/62 + .099*math.sin(1.46*i+2.14*j+.41)
            y = -44.1 + 88.2*j/56 + .083*math.cos(1.82*i-2.02*j+.15)
            base = .035*x+.081*y-.0018*x*x+.0013*x*y+.00065*y*y
            distance = ((x-3.17)/9.65)**2 + ((y+1.3)/8.1)**2
            z = base + height * max(0., 1.-distance)**3
            vertices.append((.001*x, .001*y, .001*z))
            if i*j:
                d = j*63+i
                a,b,c = d-64, d-63, d-1
                faces.extend(((a,b,c), (b,d,c)) if (i+2*j)%3 else ((a,b,d), (a,d,c)))
    if blocker:
        n = len(vertices)
        # A separate 90 micron wide triangle between the five actual ray locations.
        vertices += [(x*.001,y*.001,blocker*.001)
                     for x,y in ((5.231,1.47), (5.321,1.47), (5.276,1.56))]
        faces.append((n,n+1,n+2))
    return vertices, faces


FIXTURES = dict(current=(-1.25, 0), target=(0., 0), deeper=(-2.5, 0), mild=(-.245, 0),
                front=(-1.25, 6.), clear=(-1.25, -6.), hidden_target=(0., 6.), rear_target=(0., -6.))


def main(root, expected):
    raw = (root/"BUILD_PLAN.json").read_bytes()
    fixture.need(hashlib.sha256(raw).hexdigest() == expected, "input_plan_mismatch")
    plan = json.loads(raw)
    installed = json.loads(fixture.verified(plan["installation"]).read_bytes())
    directory = Path(installed["installation"])
    for row in installed["members"]:
        fixture.need(hashlib.sha256((directory/row["path"]).read_bytes()).hexdigest()
                     == row["sha256"], "installation_mismatch")
    module = ModuleType("m6_generation")
    module.__path__ = [str(directory/"human_eye_plugin")]
    sys.modules["m6_generation"] = module
    from m6_generation import local_refine_native, local_refine_visual
    fixture.generate = graph
    for key, spec in FIXTURES.items():
        fixture.acquire(root/key, spec, local_refine_native, local_refine_visual)
    print("New analytical registrations", len(FIXTURES))


if __name__ == "__main__":
    path, key = sys.argv[sys.argv.index("--")+1:]
    main(Path(path), key)
