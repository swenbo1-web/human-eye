"""Read-only post-lock scoring. No model, host, editing calls or product imports."""
from fractions import Fraction
from datetime import datetime, timezone
from io import BytesIO
import json
import math
from pathlib import Path
import random
import sys

import numpy as np

TOOLS = Path(__file__).resolve().parents[1]/"m4_m6_current_point_113"
sys.path.insert(0, str(TOOLS))
from check_kit_run import audit_kit
from reader import check, need, pin, put


def read(file):
    return json.loads(file.read_bytes())


def opened(locked):
    return json.loads(check(locked))


def freeze(root, stamp):
    """Build the study pins without reading shape parameters or any scores."""
    bundle = root/"joint-r1"
    package = read(bundle/"PACKAGE.json")
    archive = pin(bundle/"HumanEye-115-joint-r1.zip")
    kit = pin(bundle/"kit"/"KIT.json")
    install = pin(bundle/"installed"/"INSTALL.json")
    build = read(bundle/"build"/"INSTALL.json")
    generation = read(root/"inputs"/"GENERATION.json")
    need(archive["sha256"] == package["sha256"] and archive["bytes"] == package["bytes"]
         and kit["sha256"] == package["kit_sha256"] == opened(install)["kit_sha256"]
         and install == read(bundle/"INSTALL_PIN.json")
         and opened(kit)["source_sha256"] == opened(install)["source_sha256"] == build["source_sha256"],
         "different_kit")
    here = Path(__file__).resolve().parent
    steps = [pin(here/f) for f in ("PLAN.md", "make_cases.py", "run_one.py")]
    steps.extend(pin(TOOLS/f) for f in ("kit_acceptance.py", "check_kit_run.py", "check_acceptance.py",
                 "audit.py", "optics.py", "profile_intervals.py", "joint_fixture.py", "joint_acceptance.py"))
    order = [f"V{i}" for i in range(1,9)]
    cases = pin(root/"inputs"/"CASES.json")
    need(sorted(opened(cases)) == order+["smoke"] and generation["method"] == steps[1]
         and generation["input_box"] == [144,144,496,496], "different_draw_protocol")
    return dict(arms=["live","v2"], order=order, commit=build["commit"], time_utc=stamp, cases=cases,
                sealed_parameters_sha256=generation["draw"]["sha256"], steps=steps,
                zip=archive, kit=kit, install=install)


def arm_pins(t, plan, arm):
    need(arm in ("live", "v2"), "wrong_arm")
    cases = {}
    for n in plan["order"]:
        base = t/(n+"-"+arm)
        w = base/"cold"/"workspace"
        items = [base/"AUDIT.json", base/"ACCEPTANCE.json", base/"cold"/"RESULT.json",
                 w/"REGION.json", w/"CONTEXT.json", w/"PROFILE.json", w/"M6.json"]
        items.extend(w/"m4_actual"/f for f in ("SEAL.json", "LIVE.json", "OBSERVATION.json",
                                              "OWNER_STDOUT.json", "RPC_01.json", "RPC_02.json"))
        if arm == "live":
            items.extend(base/"interaction"/f for f in ("PROMPT.json", "ANSWER.json", "FRONT.png"))
        cases[n] = [pin(f) for f in items]
    return cases


def lock(root, arm, target):
    """Freeze all replies for an arm, before reading the evaluator's draw."""
    t = root/"trials"
    method = pin(t/"LOCK.json")
    need(method["sha256"] == target, "wrong_plan")
    plan = opened(method)
    for dep in plan["steps"]+[plan["cases"], plan["zip"], plan["kit"], plan["install"]]:
        check(dep)
    if arm == "v2":
        need(opened(pin(t/"LIVE_SEALED.json"))["method"] == method, "unlocked_choices")
    cases = arm_pins(t, plan, arm)
    return put(t/(arm.upper()+"_SEALED.json"), dict(cases=cases, method=method,
               utc=datetime.now(timezone.utc).isoformat()))


def original(shape, world):
    """Regenerate the undeformed source vertices, including Blender float storage."""
    curved = shape["carrier"] == "bow"
    width, height = (77,61) if curved else (65,67)
    rng = random.Random(shape["meshing"])
    rest, deformed = [], []
    c0, c1 = shape["origin_m"]
    co, si = math.cos(shape["angle"]), math.sin(shape["angle"])
    for row in range(height):
        for column in range(width):
            inside = 0 < column < width-1 and 0 < row < height-1
            du, dv = (rng.uniform(-.19,.19) if inside else 0. for _ in range(2))
            u, v = 2*(column+du)/(width-1)-1, 2*(row+dv)/(height-1)-1
            y = .043*v
            x = .19*math.sin(u*.226) if curved else .043*u
            z = .19*(math.cos(u*.226)-1) + .03*y if curved else x/8
            a, b = (x-c0)*co + (y-c1)*si, -(x-c0)*si + (y-c1)*co
            h = shape["height_m"]*math.exp(-.5*((a/.0055)**2+(b/.008)**2))
            rest.append((x,y,z))
            deformed.append((x,y,z+h))
            if column and row:
                rng.getrandbits(1)
    need(np.array_equal(np.array(deformed, dtype="<f4"), world), "different_material_draw")
    # Front camera looks towards world -Z. A larger depth has positive sign.
    return 1000*(np.asarray(rest, dtype="<f4").astype(float)[:,2]-world[:,2])


def physical_line(report, profile, obs, mesh, delta, peak):
    measurements = report["current"]
    rows = measurements["stations"]
    src = obs["current"]["views"]["front"]
    matrix = np.asarray(src["world_camera"])
    pitch = src["scale"]*1000/src["full_resolution"][0]
    need(np.array_equal(matrix[:3,:3], np.eye(3)) and len(rows) == 5 and
         measurements["primary_index"] == 2 and measurements["image_axis"] == "x" and
         report["positive_depth"] == "away_from_front_camera", "wrong_camera")
    signed, pixels, depth, tris = [], [], [], []
    for i, item in enumerate(profile["profile"]["stations"]):
        p = item["point"]
        face = p["triangle"]
        tri = mesh["triangles"][face]
        w = np.array(p["barycentric"])
        world = w @ mesh["world"][tri]
        need(tri.tolist() == p["ordered_vertices"] and np.min(w) > 0 and
             math.dist(world, p["world_m"]) < 1.e-10, "unbound_material")
        signed.append(float(w @ delta[tri]))
        pixels.append(p["pixel"])
        depth.append(float(1000*(matrix[2,3]-world[2])))
        tris.append(face)
        need(rows[i]["triangle"] == face and rows[i]["pixel"] == pixels[-1] and
             rows[i]["index"] == i and abs(rows[i]["depth_mm"]-depth[-1]) < 1.e-8 and
             abs(rows[i]["native_gap_mm"]-max(p[k]["native_hit_error_mm"]
                                             for k in ("front", "oblique"))) < 1.e-10 and
             abs(rows[i]["m4_depth_gap_mm"]-abs(depth[-1]-1000*obs["profile"]["stations"][i]["depth_m"]))
             < 1.e-8, "wrong_numeric_station")
    need(profile["point"]["pixel"] == pixels[2], "wrong_primary")
    for i, (x, y) in enumerate(pixels):
        t = (x-pixels[0][0])/(pixels[4][0]-pixels[0][0])
        chord_depth = depth[0]*(1.-t)+t*depth[4]
        need(y == pixels[2][1] and (i == 0 or x > pixels[i-1][0]) and
             abs(rows[i]["minus_chord_mm"]-(depth[i]-chord_depth)) < 1.e-8 and
             abs(rows[i]["offset_mm"]-(x-pixels[2][0])*pitch) < 1.e-8, "wrong_chord_or_spacing")
    hit = [bool(peak and s*peak > 0 and abs(s) >= abs(peak)/2 and abs(s) > .008) for s in signed]
    return dict(signed_delta_mm=signed, meets=hit, primary=hit[2], any=any(hit),
                adjacent=any(a and b for a,b in zip(hit,hit[1:])),
                adjacent_distinct=any(hit[i] and hit[i+1] and tris[i]!=tris[i+1] for i in range(4)),
                primary_pixel=pixels[2], chord_mm=rows[2]["minus_chord_mm"])


def arm_report(base, kind, source, mesh, delta, peak):
    cold = base/"cold"
    w = cold/"workspace"
    m4 = w/"m4_actual"
    result, live, obs = read(cold/"RESULT.json"), read(m4/"LIVE.json"), read(m4/"OBSERVATION.json")
    profile = read(w/"PROFILE.json")
    verify = audit_kit(cold,"profile")
    need(verify == read(base/"AUDIT.json") and obs["current"] == source, "audit_drift")
    numbers = read(w/"REGION.json")["numbers"]
    need(numbers["schema"] == "m6.surface_numbers.v1" and numbers["reference"] is None and
         numbers["estimate"] is None and numbers["trial_authorized"] is False and
         numbers["geometry_edit_authorized"] is False and numbers["writes"] == 0 and
         numbers["read_only"] is True and numbers["health"] == "unknown", "unexpected_authority")
    if kind == "live":
        interaction = base/"interaction"
        menu = read(interaction/"PROMPT.json")["menu"]
        reply = read(interaction/"ANSWER.json")
        delivered = json.loads(read(m4/"RPC_01.json")["text"])["menu"]
        need(menu == delivered and reply == {k: live["selection_receipt"][k] for k in ("choice","menu_id")}
             and check(source["views"]["front"]["file"]) == (interaction/"FRONT.png").read_bytes(),
             "changed_decision")
        address = live["selection_receipt"]["grid_xy"]
        for axis, field in enumerate(("columns_x_px", "rows_y_px")):
            box = live["selection"]
            need(menu[field] == [float(Fraction(box[axis]*(26-j)+box[axis+2]*j,26))
                                 for j in (9,13,17)], "menu_misregistration")
    else:
        address = [6,6]
        need(obs["work"]["policy"] == "horizontal_center" and "selection_receipt" not in live,
             "not_a_center_control")
    stations = numbers["status"] == "measured"
    if stations:
        physical = physical_line(numbers, profile, obs, mesh, delta, peak)
        need(verify["first_layers"] == 10 and result["calls"] == [2,10], "incomplete_profile")
    else:
        need(numbers["current"] is None and profile["point"] is None and result["calls"] == [2,0],
             "unreported_call")
        physical = {k:False for k in ("primary","any","adjacent","adjacent_distinct")}
        physical["reason"] = obs["reason"]
    traffic = [read(cold/("%02d" % i)/"SENT.json") for i in range(1, verify["host_calls"]+1)]
    return dict(address=address, calls=result["calls"], host_calls=verify["host_calls"],
                measured=stations, review_seconds=result["review_seconds"], seconds=result["seconds"],
                choice_wait_seconds=live.get("decision_wait_ns",0)*1.e-9,
                host_tx=sum(q["tx_bytes"] for q in traffic), host_rx=sum(q["rx_bytes"] for q in traffic),
                native_gap_mm=verify.get("host_peak_mm"), ray_gap_mm=verify.get("independent_peak_mm"),
                path_faces=verify.get("optical_audit",{}).get("path_faces",0), **physical)


def score(root, lock_sha, live_sha, centre_sha):
    t = root/"trials"
    lock_pin = pin(t/"LOCK.json")
    need(lock_pin["sha256"] == lock_sha, "wrong_plan")
    plan = opened(lock_pin)
    for dep in plan["steps"] + [plan["kit"], plan["zip"], plan["install"]]:
        check(dep)
    cases = opened(plan["cases"])
    for arm, seal_sha in zip(("live","v2"), (live_sha, centre_sha)):
        seal = pin(t/(arm.upper()+"_SEALED.json"))
        need(seal["sha256"] == seal_sha, "unexpected_result_lock")
        records = opened(seal)
        need(records["method"] == lock_pin and sorted(records["cases"]) == plan["order"] and
             records["cases"] == arm_pins(t, plan, arm), "unexpected_cases")
    draw = pin(root/"inputs"/"EVALUATOR_ONLY.json")
    need(draw["sha256"] == plan["sealed_parameters_sha256"], "different_truth")
    shapes = opened(draw)
    summaries, by_case = {}, {}
    for name in plan["order"]:
        src = opened(cases[name]["source"])
        shape = shapes[name]
        need(np.array_equal(opened(cases[name]["capture"])["object_matrix"], np.eye(4)), "wrong_space")
        with np.load(BytesIO(check(src["native"])), allow_pickle=False) as mesh:
            delta = original(shape, mesh["world"])
            peak = float(delta[np.argmax(np.abs(delta))])
            need((peak == 0) == (shape["height_m"] == 0), "wrong_baseline")
            by_case[name] = dict(peak_mm=peak, carrier=shape["carrier"])
            for arm in ("live","v2"):
                by_case[name][arm] = arm_report(t/(name+"-"+arm),arm,src,mesh,delta,peak)
    changed = [r for r in by_case.values() if r["peak_mm"]]
    need(len(changed) == 6 and len(by_case) == 8, "unbalanced_cases")
    for arm in ("live", "v2"):
        counts = {k:sum(r[arm][k] for r in changed) for k in ("primary","any","adjacent","adjacent_distinct")}
        views = [r[arm] for r in by_case.values()]
        counts.update(changes=len(changed), control_reads=sum(r[arm]["measured"] for r in by_case.values()
                      if not r["peak_mm"]), measured=sum(v["measured"] for v in views),
                      native_gap_max_mm=max(v["native_gap_mm"] or 0 for v in views),
                      ray_gap_max_mm=max(v["ray_gap_mm"] or 0 for v in views),
                      calls=list(map(sum,zip(*(v["calls"] for v in views)))))
        for key in ("choice_wait_seconds","seconds","review_seconds","host_calls","host_tx","host_rx","path_faces"):
            counts[key] = sum(v[key] for v in views)
        summaries[arm] = counts
    return dict(summary=summaries, cases=by_case, inputs=[lock_sha, live_sha, centre_sha],
                writes=0, mode="developer_assisted_no_history")


if __name__ == "__main__":
    home = Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2] == "freeze":
        plan = freeze(home, datetime.now(timezone.utc).isoformat())
        (home/"trials").mkdir()
        print(json.dumps(put(home/"trials"/"LOCK.json", plan)))
    elif sys.argv[2] == "seal":
        print(json.dumps(lock(home, *sys.argv[3:])))
    elif sys.argv[2] == "verify":
        live = score(home, *sys.argv[3:])
        need(live == read(home/"trials"/"SCORE.json"), "replay_mismatch")
        print(json.dumps(live["summary"]))
    else:
        result = score(home,*sys.argv[2:])
        print(json.dumps(result["summary"]))
        print(json.dumps(put(home/"trials"/"SCORE.json",result)))
