"""Independent v2 operator, registration, scene, paired footprint and strength checks."""
from functools import partial
from pathlib import Path
import hashlib
import json
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit_controls import verify_controls
from audit_live import inspect_all
from audit_release import audit_limit
from check_paired_controls import native
from verify_scope import angles, close, face_data, geom, project, read, trace, visible

check = geom.check


def run(parent):
    start = time.perf_counter()
    lock = read(parent/"PLAN_LOCK.json")
    for script, identity in lock["controls"].items():
        check(hashlib.sha256((HERE/script).read_bytes()).hexdigest() == identity, "changed_input")
    rows = inspect_all(parent, verifier=partial(verify_controls, directed=True))
    check(list(rows) == ["none", "toward", "away"], "sessions")
    previous = None
    base_visible = {}
    footprint = {}
    z_difference = {}
    for name, row in rows.items():
        spec = geom.doc(lock["plans"][name])
        w = parent/name/"workspace"
        view = read(w/"m4_actual/OBSERVATION.json")
        profile, local = [read(w/(k+".json")) for k in ("PROFILE", "CONTEXT")]
        for result in (profile, local):
            result.pop("binding_sha256")
        fixed = (spec["current"], view["request"], view["current"], view["point"],
                 view["profile"], profile, local)
        if name == "none":
            previous = fixed
            check(not spec["reference"] and row["status"] is None and
                  local["status"] == "inconclusive", "unpaired")
            continue
        check(previous == fixed, "changed_current")
        study = read(w/"STUDY.json")
        check(study["status"] == "bounded_estimate" and study["report"]["stage"] == "complete",
              "no_estimate")
        row["residual"] = audit_limit(spec, study)
        cfg = spec["reference"]
        meta = geom.doc(cfg["registration"])
        src = geom.doc(meta["input"])["sources"]
        cams = geom.doc(meta["capture"]["current"])["cameras"]
        check(cams == geom.doc(meta["capture"]["historical"])["cameras"], "camera_change")
        check(src["current"] == view["current"], "unexpected_source")
        data = native(src["current"]["native"])
        x, tri = data["world"], data["triangles"]
        ref = native(src["historical"]["native"])["world"]
        direction = 1 if name == "toward" else -1
        ids, faces, edges = trace(tri, x, ref, cfg["scope"], study, direction=direction)
        box = project(x, tri, src["current"]["views"]["front"], cfg["scope"], faces, ids)
        check(not box["outside_vertices"] and box["outside_mm2"] == 0, "footprint")
        footprint[name] = ids, faces, study["report"]["fixed_boundary"]
        if name == "toward":
            base_visible = visible(x, tri, cams, faces)
        else:
            check(footprint[name] == footprint["toward"], "footprint_changed")
        row["historical_visibility"] = visible(ref, tri, cams, faces)
        row["base_visibility"] = base_visible
        delta = (ref-x)*1000
        z_difference[name] = delta[ids,2]
        for i, station in enumerate(profile["profile"]["stations"]):
            point = station["point"]
            a = np.array(point["barycentric"]) @ delta[tri[point["triangle"]],2]
            close(a, study["report"]["stations"][i]["current_minus_old_mm"])
            if i == 2:
                row["primary_delta_mm"] = a
        trial = study["candidate"]
        ratio = trial["fraction"]
        limits = cfg["scope"]
        distance = abs(z_difference[name])
        upper = min(1., limits["peak_mm"]/max(distance), limits["total_mm"]/sum(distance))
        check(np.floor(upper*64) == ratio*64, "strength")
        close(sum(distance)*ratio, trial["total_mm"])
        close(max(distance)*ratio, trial["peak_mm"])
        guess = x.copy()
        guess[ids] += ratio*(ref-x)[ids]
        row["computed_visibility"] = visible(guess, tri, cams, faces)
        close(max(angles(guess, tri, edges)-angles(x, tri, edges)), trial["max_added_bend_deg"])
        cos = np.sum(face_data(guess, tri)[0][faces]*face_data(x, tri)[0][faces], axis=1)
        check(min(cos) > 0 and trial["max_added_bend_deg"] <= 8, "orientation")
        row["fraction"] = ratio
        row["vertices"] = len(ids)
        row["faces"] = len(faces)
        row["boundary"] = len(footprint[name][2])
    check(rows["toward"]["primary_delta_mm"] > 0 > rows["away"]["primary_delta_mm"], "centres")
    return dict(sessions=rows, current_equal=True, visibility_worlds=5, edits=0,
                seconds=time.perf_counter()-start)


if __name__ == "__main__":
    result = run(Path(sys.argv[1]).resolve(strict=True))
    with Path(sys.argv[2]).open("x", encoding="ascii") as stream:
        json.dump(result, stream, indent=2, allow_nan=False)
    print(json.dumps({k: [v["status"], v.get("primary_delta_mm"), v["peak_mm"]]
                      for k, v in result["sessions"].items()}))
