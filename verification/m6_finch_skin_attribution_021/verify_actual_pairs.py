"""Bind exact new proper intersections to actual Blender triangles after tessellation."""
from collections import Counter
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_io import CYCLE,PRIVATE,arrays,artifact,checked,fresh,read


def triangle_key(polygon, ordered_vertices):
    return int(polygon), tuple(sorted(int(v) for v in ordered_vertices))


def actual_keys(pose):
    return Counter(triangle_key(n,t) for n,t in
                   zip(pose["triangle_polygon_ids"],pose["faces"],strict=True))


def check():
    begin = time.perf_counter()
    evaluation = read(PRIVATE/"EVALUATION.json")
    executed = read(PRIVATE/"EXECUTED.json")
    poses = {}
    for condition, evidence in executed["conditions"].items():
        receipt = read(checked(evidence["independent_evaluation"]))
        poses[condition] = {p["pose"]:actual_keys(arrays(checked(p["arrays"])))
                            for p in receipt["poses"]}
    summary = {}
    for condition, comparisons in evaluation["comparisons_to_original"].items():
        by_pose = {}
        for pose, record in comparisons.items():
            old,new=poses["original"][pose],poses[condition][pose]
            count, unresolved, by_domain = 0, 0, {}
            for name,domain in record["intersection_domains"].items():
                confirmed, unresolved_rows = [],[]
                for item in domain["definite_new"]:
                    pair=item["after"]
                    if not pair["proper_transverse_crossing"]:
                        continue
                    keys = [triangle_key(p,t) for p,t in zip(pair["native_polygon_rows"],
                                                          pair["source_triangle_vertex_ids"],strict=True)]
                    rows = pair["triangle_rows"]
                    if all(old[key]==new[key]==1 for key in keys):
                        confirmed.append(rows)
                    else:
                        unresolved_rows.append(rows)
                count+=len(confirmed)
                unresolved+=len(unresolved_rows)
                by_domain[name]=dict(new_proper_triangles_exact_on_actual_before_and_after=confirmed,
                                    unknown_correspondence_due_to_tessellation=unresolved_rows)
            by_pose[pose]=dict(confirmed_new_proper_pairs_lower_bound=count,
                               original_frozen_proper_pairs_unbound=unresolved,by_domain=by_domain)
        summary[condition]=by_pose
    fresh(PRIVATE/"ACTUAL_INTERSECTION_WITNESSES.json",dict(cycle_id=CYCLE,actual_original_reopen_and_pose_identity=True,
        scope="Only exact-predicate new proper intersections whose two original triangle keys occur uniquely in both actual Blender tessellations. It is a lower bound. Changed diagonals elsewhere remain unaudited.",
        pairs_unchanged_inputs=artifact(PRIVATE/"EVALUATION.json"),executed=artifact(PRIVATE/"EXECUTED.json"),
        results=summary,wall_s=time.perf_counter()-begin))
    print({name:{pose:row["confirmed_new_proper_pairs_lower_bound"] for pose,row in by_pose.items()}
           for name,by_pose in summary.items()})


if __name__=="__main__":
    check()
