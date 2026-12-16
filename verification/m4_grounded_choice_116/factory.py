"""New registered inputs from the clean scans and fresh mathematical surfaces.

Only the evaluator runs this file. The production selector sees no generator,
source identity, draw, other examples, reference, mask or evaluator output.
"""
import json
from pathlib import Path
import math
import random
import subprocess
import sys
sys.dont_write_bytecode = True

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m4_assisted_inspection_115"))
from make_cases import prepare, capture, need, check, pin, put
from commission_current import preflight_current_mesh

SOURCE = "83ebafbd63ed89eb9e1b58b5b553a6c112c9c489"
FILES = ("framing.json", "lab.py", "make_cases.py", "orient.py")


def sources(folder, scans):
    """Use the original public registration landmarks and geometry operations."""
    folder.mkdir()
    pins = []
    for name in FILES:
        path = folder/("changes114.py" if name == "make_cases.py" else name)
        raw = subprocess.check_output(["git", "show", SOURCE+":verification/m4_m6_reference_value_114/"+name],
                                      cwd=HERE)
        with path.open("xb") as f:
            f.write(raw)
        pins.append(pin(path))
    sys.path.insert(0, str(folder))
    from orient import read, frame
    valid, rejected = [], []
    landmark = json.loads((folder/"framing.json").read_bytes())
    for key in "ABCDEFGH":
        item = pin(scans/"raw"/key/"28000.npz")
        info = json.loads((scans/"raw"/key/"REDUCTION.json").read_bytes())
        target = next(row for row in info["outputs"] if row["target"] == 28000)
        need(target["sha256"] == item["sha256"], "different_input")
        vertices, faces = read(scans, key)
        frame(scans, key, landmark[key])
        try:
            preflight_current_mesh(len(vertices), faces)
        except ValueError as e:
            rejected.append(dict(tag=key, reason=str(e), raw=item))
            continue
        valid.append(key)
        pins.append(item)
    put(folder/"QUALIFICATION.json", dict(accepted=valid, rejected=rejected))
    return valid, pins


def draws(tags, rng):
    items = []
    for tag in tags:
        seed = rng.getrandbits(40)
        for sign in (0, -1, 1, rng.choice((-1, 1))):
            observed = dict(carrier=tag, meshing=seed, sign=sign)
            if sign:
                observed["site"] = dict(xy_mm=[rng.uniform(-18, 18) for _ in range(2)],
                                        angle_rad=rng.uniform(0, math.pi),
                                        sigma_mm=[rng.uniform(5,7), rng.uniform(7,9)])
            items.append(observed)
    rng.shuffle(items)
    return {"P%02d" % (i+1): row for i, row in enumerate(items)}


def shape_mesh(shape):
    """Reuse the 113 topology and the 114 connected local depth perturbation."""
    from make_sources import generate
    from changes114 import modify
    from orient import read, frame
    name = shape["carrier"]
    if len(name) == 1:
        raw = Path(ARGS["scans"])
        markers = json.loads((Path(ARGS["helpers"])/"framing.json").read_bytes())
        rot, ratio, origin = frame(raw, name, markers[name])
        verts, faces = read(raw, name)
        rest = ((verts-origin) @ rot.T * ratio).astype("<f4").astype(float)
    else:
        verts, faces = generate(dict(carrier="bow" if name == "waves" else "plane",
                                     meshing=shape["meshing"], origin_m=[0.,0.],
                                     angle=0., height_m=0.))
        rest = np.asarray(verts)
        x, y = rest[:,0].copy(), rest[:,1].copy()
        if name == "waves":
            rest[:,2] += .0008*np.sin(153*x-49*y) + .00045*np.sin(189*y)
        elif name == "saddle":
            rest[:,2] = 3.5*(x*x-y*y) + .1*y
        elif name == "dome":
            rest[:,2] = np.sqrt(.122**2 - x*x - y*y) - .122 + .05*x
        else:
            raise ValueError("unsupported_carrier")
        faces = np.asarray(faces, dtype="<i4")
        rest = rest.astype("<f4").astype(float)
    sign = shape["sign"]
    try:
        v = modify(rest, faces, shape.get("site"), sign).astype("<f4")
    except ValueError as exc:
        if str(exc) != "background_landmark":
            raise
        # Missing source support is an intervention failure, never a new draw.
        v = rest.astype("<f4")
    return v.tolist(), faces.tolist()


def parent(root, scans, binary, install, smoke):
    root.mkdir()
    helpers = root/"registration"
    tags, locks = sources(helpers, scans)
    config = put(root/"LOCATIONS.json", dict(scans=str(scans), helpers=str(helpers)))
    if smoke:
        cases = dict(smoke=dict(carrier="dome", meshing=620116, sign=1,
                            site=dict(xy_mm=[0.,0.], angle_rad=.4, sigma_mm=[6.,8.])))
    else:
        cases = draws(tags+["saddle", "waves", "dome"], random.SystemRandom())
    prepare(root/"inputs", binary, install, cases=cases, generator=Path(__file__).resolve(),
            supporting=[config, *locks])


if __name__ == "__main__":
    if "--" in sys.argv:
        folder, key = sys.argv[sys.argv.index("--")+1:]
        home = Path(folder)
        cfg = pin(home/"GENERATION.json")
        need(cfg["sha256"] == key, "wrong_generation")
        plan = json.loads(check(cfg))
        ARGS = json.loads(check(plan["dependencies"][0]))
        sys.path.insert(0, ARGS["helpers"])
        capture(home, key, generator=Path(__file__).resolve(), build_mesh=shape_mesh)
    else:
        need(sys.flags.isolated and sys.dont_write_bytecode and len(sys.argv)==6 and
             sys.argv[-1] in ("smoke","study"), "arguments")
        parent(*(Path(p).resolve() for p in sys.argv[1:5]), smoke=sys.argv[-1]=="smoke")
