"""Create only new synthetic sources in a private background Blender."""
from pathlib import Path
import math
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m4_assisted_inspection_115"))
from make_cases import capture, prepare, pin


# Each extra triangle shadows a *different* material location in a chosen
# direction. The original 30 degree side view has azimuth zero. The plan and
# scoring roles below never enter the product.
TURNS = [45,-45,90,-90,135,-135,180]
MARKS = [-.006743, -.002175, .002134717, .006518]
SOURCES = {
    "clear": [],
    "narrow": [(0,2,.024,.0000008)],
    "shift": [(0,2,.024,.000065), (45,0,.028,.00004)],
    "several": [(0,g,.026,.000070) for g in range(4)]+
               [(d,k,.029,.000065) for k,d in enumerate(TURNS[:4])],
    "closed": [(0,2,.026,.00007)]+[(d,k%4,.029,.000045) for k,d in enumerate(TURNS)],
    "far": [(0,2,-.024,.000030)],
    "front": [(None,2,.024,.00004)],
    "curve": [(0,1,.026,.0001), (-45,3,.025,.00006), (45,2,.029,.00007)],
    "contact": [(0,1,.024,.00009)]*2,
}


def geometry(case):
    from make_sources import generate
    import numpy as np

    vertices, triangles = generate(dict(carrier="bow" if case["curved"] else "plane",
                        meshing=case["seed"], origin_m=[.004,-.003], angle=.61,
                        height_m=.0022 if case["curved"] else 0.))
    # Intersect each intended front location with the actual meshed carrier.
    faces = np.array(vertices)[np.array(triangles)]
    for azimuth, gap, elevation, radius in case["traps"]:
        x = MARKS[gap]
        p = np.array([x,0.])
        ids = np.flatnonzero(((faces[:,:,:2].min(axis=1) <= p)
                             & (faces[:,:,:2].max(axis=1) >= p)).all(axis=1))
        valid = []
        for i in ids:
            corners = faces[i]
            w = np.linalg.solve(np.vstack((corners[:,:2].T,np.ones(3))), [*p,1.])
            if min(w) > 0:
                valid.append(float(w @ corners[:,2]))
        z, = valid
        angle = math.radians(azimuth or 0)
        shift = 0. if azimuth is None else math.tan(math.radians(30))*elevation
        cx,cy = x+shift*math.cos(angle),shift*math.sin(angle)
        h = .0006
        start = len(vertices)
        vertices.extend([(cx-radius,cy-h,z+elevation), (cx+radius,cy-h,z+elevation),
                         (cx,cy+h,z+elevation)])
        triangles.append((start,start+1,start+2))
    return vertices, triangles


if __name__ == "__main__":
    if "--" in sys.argv:
        folder, key = sys.argv[sys.argv.index("--")+1:]
        capture(Path(folder),key,generator=Path(__file__).resolve(),build_mesh=geometry)
    else:
        folder, binary, install = (Path(k).resolve() for k in sys.argv[1:])
        cases = {k:dict(curved=k=="curve",traps=v,seed=3188721+(k=="curve"))
                 for k,v in SOURCES.items()}
        prepare(folder,binary,install,cases=cases,generator=Path(__file__).resolve(),
                supporting=[pin(HERE.parent/"m4_assisted_inspection_115"/"make_cases.py")])
