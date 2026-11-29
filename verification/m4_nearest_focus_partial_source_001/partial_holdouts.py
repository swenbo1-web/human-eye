"""Independent held-out rectangular passages with finite, tangent, and disjoint source windows."""
import argparse
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIOR = ROOT.parent / "M4-NEAREST-FOCUS-RECTANGULAR-CHANNEL-001" / "review/admin"
sys.path.insert(0, str(PRIOR))
import channel_holdouts as prior

F = Fraction
g = prior.g
# (depth count between ends, basis, global rotation, near/far X, near/far Y).
# Each signed threshold is in units of 1/64 m at the target plane.
CASES = {
    "p31": (12, prior.IDENT, g.SIDE, (1, F(1,2)), None),
    "p32": (15, prior.IDENT, g.around_y, (1, F(3,2)), None),
    "p33": (14, prior.IDENT, g.UP, (-1, 1), (1, F(-1,2))),
    "p34": (17, prior.IDENT, g.SIDE, None, (1, 1)),
    "p35": (15, prior.IDENT, g.around_y, (1, 1), (1, 0)),
    "p36": (15, prior.IDENT, g.around_y, (1, 1), (1, F(1,4))),
    "p37": (15, prior.IDENT, g.around_y, (1, 1), (1, F(-1,8))),
    "p38": (18, prior.ROT, g.UP, (-1, F(3,4)), None),
    "p39": (19, prior.ROT, g.SIDE, None, (-1, F(1,2))),
    "p40": (13, prior.IDENT, g.UP, (1, F(-5,2)), None),
}

def bounds(center, cut):
    if cut is None:
        return ((center-20,center+20),(center-20,center+20))
    sign, threshold = cut
    if sign == 1:
        return ((center+threshold,center+18),(center-18,center))
    return ((center-18,center-threshold),(center,center+18))

def geometry(key):
    count, basis, rotation, xcut, ycut = CASES[key]
    center = (49,-91)
    near_x, far_x = bounds(center[0], xcut)
    near_y, far_y = bounds(center[1], ycut)
    outer = (center[0]-26,center[1]-28,center[0]+26,center[1]+28)
    rows = [(F(7,16),outer), (F(1,2),(near_x[0],near_y[0],near_x[1],near_y[1]))]
    for i in range(count-2):
        z = F(1,2)+F(i+1,64)
        rect = (center[0]-18+i%2,center[1]-20-i%3,center[0]+19+i%3,center[1]+21+i%2)
        rows.append((z,rect))
    rows.extend([(F(1),(far_x[0],far_y[0],far_x[1],far_y[1])), (F(9,8),outer)])
    rings = [g.ring(z,[prior.uv(basis,p) for p in g.rectangle(*limits)]) for z,limits in rows]
    data = g.build_case(key,"source_window",rotation,rings,(F(0),F(0)))
    direction, truth = prior.solve(data,basis)
    data["clear_direction_world"] = None
    if direction is not None:
        data["clear_direction_world"] = [float(sum(a*b for a,b in zip(row,direction))) for row in rotation]
    return data, truth

def generate(folder):
    folder.mkdir(parents=True,exist_ok=True)
    assert not (folder/"INDEX.json").exists(), "Inputs already pinned"
    index = {}
    values = {}
    for key in CASES:
        data, truth = geometry(key)
        body = g.canonical(data)
        path=folder/(key+".json")
        if path.exists():
            assert path.read_bytes()==body, "Preflight input changed"
        else:
            path.write_bytes(body)
        values[key] = truth
        index[key] = dict(sha256=sha256(body).hexdigest(),open=data["clear_direction_world"] is not None,
                          section_count=len(data["sections"]),shape=data["shape"])
    assert values["p35"]["feasible_source_area_fraction"] == values["p36"]["feasible_source_area_fraction"] == "0"
    assert all(values[key]["individual_positive_width"]==[True,True] for key in ("p35","p36"))
    assert values["p37"]["class_name"]=="partial_face" and values["p40"]["class_name"]=="partial_face"
    assert values["p40"]["feasible_source_area_fraction"]=="1"
    (folder/"INDEX.json").write_bytes(g.canonical(index))
    (folder.parent/"EXACT_WINDOWS.json").write_bytes(g.canonical(values))
    print(sha256((folder/"INDEX.json").read_bytes()).hexdigest(),[(k,v["feasible_source_area_fraction"]) for k,v in values.items()])

if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command",choices=("generate","run"))
    cli.add_argument("destination")
    cli.add_argument("site",nargs="?",type=Path)
    opt=cli.parse_args()
    if opt.command=="generate":
        generate(Path(opt.destination))
    else:
        prior.prev.harness(HERE).run(opt.destination,opt.site)
