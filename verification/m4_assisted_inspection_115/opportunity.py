"""Post-hoc front-ray coverage for the nine positions. Not another live arm.

Only previously locked evaluation data are used. No menu is changed. Results
are geometric opportunities, not certifications of the oblique view, whole
profile continuity, another selection or a user's preferred restoration.
"""
from fractions import Fraction
from io import BytesIO
from itertools import product
from pathlib import Path
import json
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import original, opened, read, pin, put, need, check
from optics import Rays


def count_opportunities(root, scores_sha):
    scores = pin(root/"trials"/"SCORE.json")
    need(scores["sha256"] == scores_sha, "different_scores")
    actual = opened(scores)
    plan = pin(root/"trials"/"LOCK.json")
    need(plan["sha256"] == actual["inputs"][0], "different_lock")
    lock = opened(plan)
    cases = opened(lock["cases"])
    draw = pin(root/"inputs"/"EVALUATOR_ONLY.json")
    need(draw["sha256"] == lock["sealed_parameters_sha256"], "different_inputs")
    shapes = opened(draw)
    result = {}
    for name, case in actual["cases"].items():
        peak = case["peak_mm"]
        if not peak:
            continue
        files = cases[name]
        src = opened(files["source"])
        photo = src["views"]["front"]
        cam, = [item for item in opened(files["capture"])["cameras"]
                if item["world_camera"] == photo["world_camera"]]
        # Use the locked study box. The historical menu is unnecessary here.
        box = [144,144,496,496]
        with np.load(BytesIO(check(src["native"])), allow_pickle=False) as data:
            mesh = {k:data[k] for k in data.files}
        delta = original(shapes[name], mesh["world"])
        ray = Rays(mesh, photo, cam["clip"])
        hits = {}
        for i,j in product(range(2,11), (4,6,8)):
            xy = [float(Fraction(box[k]*(25-2*v)+box[k+2]*(1+2*v),26)) for k,v in enumerate((i,j))]
            hit = ray.hit(xy)
            need(hit is not None, "missing_front")
            value = float(hit["w"] @ delta[mesh["triangles"][hit["face"]]])
            hits[i,j] = value
        rows = {}
        for x,y in product((4,6,8), repeat=2):
            raw = [hits[x+i,y] for i in range(-2,3)]
            ok = [bool(z*peak>0 and abs(z)>=abs(peak)/2 and abs(z)>.008) for z in raw]
            for arm in ("v2","live"):
                r = case[arm]
                if r["measured"] and [x,y] == r["address"]:
                    need(max(abs(a-b) for a,b in zip(raw,r["signed_delta_mm"])) < 1.e-8
                         and ok == r["meets"], "real_arm_disagrees")
            rows[x,y] = (int(ok[2]),int(any(ok)),int(any(a and b for a,b in zip(ok,ok[1:]))))
        result[name] = dict(eligible_positions=list(map(sum,zip(*rows.values()))),
                            weight_per_position="1/9", front_rays=ray.count)
    counts = [r["eligible_positions"] for r in result.values()]
    eligible = list(map(sum,zip(*counts)))
    return dict(schema="m4.assisted_opportunities.v1", stage="posthoc_front_only", cases=result,
                source_sha256=scores_sha, criteria=["primary","any","adjacent"],
                opportunities=eligible, slots=len(counts)*9,
                expected_changed_cases_if_uniform=[v/9 for v in eligible],
                upper_bounds=[sum(n>0 for n in axis) for axis in zip(*counts)],
                live_calls=0)


if __name__ == "__main__":
    home = Path(sys.argv[1]).resolve(strict=True)
    response = count_opportunities(home,sys.argv[2])
    print(json.dumps(response))
    put(home/"trials"/"OPPORTUNITY.json", response)
