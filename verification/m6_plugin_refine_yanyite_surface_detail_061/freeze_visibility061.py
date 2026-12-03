"""Seal 061 independent ordinary, surface and first-layer criteria before trials."""
from fractions import Fraction
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from visibility061 import evaluate, exact_relation, pin


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061")
PRODUCT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
CONTRACT = "4b2b8af0387ebee56c436b5d3eaccbe47b3581f1:docs/M6_PLUGIN_REFINE_YANYITE_SURFACE_DETAIL_061_TASK.md"


def controls():
    """Exact injected screens exercise interior, seam and finite-depth boundaries."""
    frac = lambda xyz: tuple(Fraction(n) for n in xyz)
    t = tuple(map(frac, ((0, 0, -2), (2, 0, -2), (0, 2, -2))))
    near, far = Fraction(-8), Fraction(-1, 100)
    tolerance = Fraction(2, 10**6)
    b = tuple(map(frac, ((.2, .2, -1), (.25, .2, -1), (.2, .25, -1))))
    obscured = exact_relation(t, b, (near, far), tolerance, self_identity=False, target_ids=[0, 1, 2], blocker_ids=[0, 1, 2])
    b = tuple((x, y, z-2) for x, y, z in b)
    behind = exact_relation(t, b, (near, far), tolerance, self_identity=False, target_ids=[0, 1, 2], blocker_ids=[0, 1, 2])
    b = tuple(map(frac, ((2, 0, -2), (0, 2, -2), (2, 2, -2))))
    seam = exact_relation(t, b, (near, far), tolerance, self_identity=True, target_ids=[0, 1, 2], blocker_ids=[1, 2, 3])
    fake_seam = exact_relation(t, b, (near, far), tolerance, self_identity=False, target_ids=[0, 1, 2], blocker_ids=[1, 2, 3])
    b = tuple((x, y, -z) for x, y, z in t)
    outside = exact_relation(t, b, (near, far), tolerance, self_identity=False, target_ids=[0, 1, 2], blocker_ids=[0, 1, 2])
    overlap_tie = exact_relation(t, t, (near, far), tolerance, self_identity=False, target_ids=[0, 1, 2], blocker_ids=[0, 1, 2])
    verdicts = {"thin_interior_no_target_vertex_under_it": obscured, "thin_same_projection_behind": behind,
                "exact_on_same_native_edge": seam, "coincident_edge_foreign_occurrence": fake_seam,
                "behind_camera_excluded_by_real_finite_ray": outside, "coincident_area_foreign_occurrence": overlap_tie}
    expected = ("occluded", "clear", "clear", "unknown", "clear", "unknown")
    if tuple(entry[0] for entry in verdicts.values()) != expected:
        raise ValueError("An exact closed-screen relation changed")
    # Whole-evaluation test also verifies transformed broad phase and same-mesh blocker.
    pose = np.eye(4)
    model = np.eye(4)
    model[0, 0], model[1, 1] = .5, .25
    model[:3, 3] = [.25, -.125, 0.]
    together = [list(map(float, p)) for p in t] + [[.2, .2, -1.], [.25, .2, -1.], [.2, .25, -1.]]
    data = {("object", "native"):{"matrix": model, "points": np.asarray(together, dtype=np.float32),
                                     "triangles": np.array([[0, 1, 2], [3, 4, 5]])}}
    first = evaluate(data, {"matrix_world": pose.tolist(), "clip_start": .01, "clip_end": 8.}, ("object", "native"), [0], 1.)
    if first["status"] != "occluded" or first["witnesses"]["occluded"]["blocker_face"] != 1:
        raise ValueError("Actual affine broad phase missed a same occurrence interior blocker")
    return {"exact_mathematical_controls": verdicts, "same_occurrence_affine_screen": first}


def main():
    output = ROOT/"audit"/"FROZEN_061_VISIBILITY_001.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).with_name("visibility061.py")
    before = perf_counter()
    replayed = controls()
    with output.open("x", encoding="utf-8") as stream:
        json.dump({"cycle": "M6-PLUGIN-REFINE-YANYITE-SURFACE-DETAIL-061", "contract": CONTRACT, "unchanged_ordinary_product": PRODUCT,
                   "independent_visibility_source": pin(source), "controls": replayed, "offline_controls_elapsed_s": perf_counter()-before,
                   "truth_access": "Source shape, annotation and actual endpoint captures only. No healthy coordinates, damage recipe, or score domain pass/fail used.",
                   "require_zero_control": ["Actual original scene and isolated zero-amplitude composed layer; real same cameras/current native captures bound to the bytes and process.",
                                            "Exact base object/native control coordinates, source ordered polygon/face/loop ids and material references. Parent triangle UV and corner normals carried by known affine combinations. Preserve real original quad diagonal across all child facets. Confirm identical expected normal mode rather than assuming geometric zero implies rendered zero.",
                                            "Validate native parent coverage/winding and no duplicate overlay. A child root plus three interior-ring samples is insufficient without the actual child face union and boundary. Calibrate actual same-state image noise before comparing zero layer shading."],
                   "true_effect_and_protection": ["Actual off/on states use identical evaluated refined topology and original material/UV mapping. Derive exactly which children are affected from actual nonzero new controls; fail on source vertex, hard protect, boundary, other layers or outside-permission movement. Lock every registered orange-line material point within any intersecting moved support; zero fixed edge alone is insufficient where a line crosses a moved triangle.",
                                                  "Use continuous closed orthographic screen overlaps in both actual poses and both settled endpoint states. Ignore certified same-native shared seams only. Preserve blocked/unknown, whole affected triangle coverage and real narrow interior foreground negative. Strict early refusal before production writes, or record rollback/cleanup if isolated detail trial changes shapes.",
                                                  "Run original mesh contact/orientation method on both actual same-topology endpoint snapshots, retaining pre-existing contact categories, unknowns, physical source labels and full wrapper cost. Additional pixels identify visible evidence separately from physical probes.",
                                                  "Audit 1.02 mm maximum, original exact total 0.530519 mm (full-precision source permitted), 0.55 surface gradient and .002 mm original numeric. Motion checks use actual rounded surface child vertices; original base and zero/on state comparability kept separate. Sample metric does not replace area-weighted reporting by independent scorer."],
                   "ordinary_gate": "Only actual ordinary structured control which proves existing native identity gate refuses the evaluated topology mismatch qualifies, with no previews or no-authorization mutation. Isolated Blender evaluation/save remains a research prototype. Require ordinary negative, actual file identity and independent cold on/off/on data before claiming a deliverable.",
                   "custody": "Keep roles and actual source bytes, evaluated scene frame, objects and occurrence IDs, original pixel cameras, world arrays and native material lineage, calibration at both states, first failures, and owner cleanup separate. No model or shared Blender used."},
                  stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")
    print(pin(output))


if __name__ == "__main__":
    main()
