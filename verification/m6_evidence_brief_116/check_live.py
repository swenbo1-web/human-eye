"""Independent host, first-layer and paired checks on the fresh 116 receipts.

This audit uses archived readbacks, never a stored brief as geometric evidence.
Only the source verification helpers are imported, without a plugin or Blender.
"""
from io import BytesIO
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_reference_surface_114"))
from audit_live import business
from check_acceptance import verify_host
from audit import as_bytes, check_rpc, check_seal, digest, fetch, MODE, no_authority, read, unpack
from optics import Rays, require, trace_profile
from verify_scope import angles, close, metric, project, trace, visible


def arrays(src):
    with np.load(BytesIO(fetch(src["native"])), allow_pickle=False) as data:
        return dict(data)


def grid_receipt(home, expected, box):
    """Cross-check the v4 grid at the original centre or last horizontal option."""
    seal = read(home/"SEAL.json")
    obs, live = unpack(seal["observation"]), unpack(seal["live"])
    method = unpack(expected)
    fetch(method["reader"])
    unpack(method["installation"])
    reg = unpack(method["registration"])
    require(reg["schema"] == "m4.current_registration.v4" and reg["focus_policy"] == "assisted_grid"
            and seal["method"] == expected and seal["registration"] == method["registration"]
            and obs["registration"] == method["registration"]
            and obs["current"] == reg["current"] and obs["execution_authority"] is False, "v4_source")
    for k in ("source", "native"):
        require(fetch(reg["current"][k]) == fetch(reg["files"][k]), "v4_arrays")
    for k in ("front", "oblique"):
        require(fetch(reg["current"]["views"][k]["file"]) == fetch(reg["files"]["views"][k]), "v4_picture")
    src = reg["current"]
    require(src["source"]["sha256"] == method["source_sha256"] == live["source"]["sha256"]
            and obs["status"] == seal["status"] and obs["request"] == dict(region_xyxy_px=box)
            and reg["region_xyxy_px"] == live["selection"] == box and live["tool_calls"] == 2, "v4_live")
    for item in (obs, live, seal):
        no_authority(item)
    first, second = map(unpack, live["rpc"])
    image = fetch(src["views"]["front"]["file"])
    issued = check_rpc(first, 1, {"mode": MODE}, image)
    choice = read(home.parent.parent/"CHOICE.json")
    menu, response = choice["menu"], choice["response"]
    require(issued["menu"] == menu and menu["menu_id"] == response["menu_id"]
            and menu["region_xyxy_px"] == box and choice["photo_sha256"] == digest(image)
            and len(menu["rows"]) == 5 and all(len(r) == 5 for r in menu["rows"])
            and len(set(sum(menu["rows"], []))) == 25, "v4_menu")
    chosen = check_rpc(second, 2, dict(mode=MODE, region_xyxy_px=box, photo_ref=issued["photo_ref"], **response))
    require(chosen["photo_ref"] == issued["photo_ref"] and chosen["region_xyxy_px"] == box
            and chosen["status"] == obs["status"] and chosen["point"] == obs["point"]
            and chosen["selection"] == live["selection_receipt"] == obs["work"]["selection"], "v4_choice")
    if chosen["point"] is not None:
        require(chosen["evidence_ref"] and chosen["evidence_sha256"] == live["evidence_sha256"]
                == seal["observation"]["sha256"], "v4_proof")
    else:
        require(chosen["status"] == "unknown" and "evidence_ref" not in chosen, "v4_unknown")
    return obs, live


def measurement(root, pin):
    job = unpack(pin)
    plan = read(root/"PLAN.json")
    work = root/"workspace"
    home = work/"m4_actual"
    actual = read(home/"OWNER_STDOUT.json")
    for name in ("seal", "live", "observation"):
        require(fetch(actual[name]) == (home/(name.upper()+".json")).read_bytes(), "different_output")
    m4check = grid_receipt if job["mode"] == "assisted_grid" else check_seal
    obs, live = m4check(home, plan["owner"], job["region"])
    require(plan["owner_plan_sha256"] == pin["sha256"]
            and fetch(plan["current"]) == fetch(obs["current"]["source"])
            and obs["current"] == unpack(job["current"])["current"]
            and live["host_port"] == read(root/"READY.json")["port"], "source")
    if job["mode"] in ("assisted_grid", "assisted_horizontal"):
        seq = read(root/"CHOICE.json")
        menu, action = seq["menu"], seq["response"]
        mid = len(menu["rows"])//2
        choice = job["selection"]
        code = "skip" if choice == "skip" else menu["rows"][mid][-1 if choice == "offset" else mid]
        require(action == dict(choice=code, menu_id=menu["menu_id"])
                and all(live["selection_receipt"][k] == v for k,v in action.items())
                and seq["photo_sha256"] == digest(fetch(obs["current"]["views"]["front"]["file"])),
                "agent_selection")
        if code != "skip":
            x, y, x1, y1 = job["region"]
            col = 10 if choice == "offset" else 6
            for i, row in enumerate(obs["profile"]["stations"]):
                require(row["pixel"] == [(26*x+(2*col+2*i-3)*(x1-x))/26, (y+y1)/2], "moved_selection")
    reply = read(work/"REGION.json")
    profile = read(work/"PROFILE.json")
    for item in (profile, reply):
        no_authority(item)
    record = read(root/"RESULT.json")
    require(fetch(record["response"]) == (work/"REGION.json").read_bytes(), "owner_receipt")
    skipped = job["selection"] == "skip"
    n = 0 if skipped else 10 if job["profile"] else 2
    total = n + (4 if skipped else 5)
    start, stop, closed = (read(root/(k+".json")) for k in ("BEFORE", "AFTER", "BLENDER_CLOSED"))
    require(reply["calls"] == record["calls"] == dict(m4=2, m6=n)
            and not start["dirty"] and not start["auto_save"] and closed["pid"] == start["pid"]
            and closed["exit_code"] == 0 and not closed["forced"] and stop == dict(start, requests=total)
            and b"Blender quit" in (root/"BLENDER.log").read_bytes() and not (work/"STATE.json").exists()
            and not any((work/"delivery").iterdir()), "scene")
    wire = business(root, n) if n else {}
    if skipped:
        packet = json.loads(read(root/"01"/"RX.bin")["result"]["result"].removeprefix("HUMAN_EYE_BLENDER_MCP:"))
        binding = packet["result"]
        require(live["binding"] is None and profile["point"] is obs["point"] is None
                and not read(work/"M6.json")["records"] and not (work/"STUDY.json").exists(), "fallback")
    else:
        binding = live["binding"]
        require(profile["binding_sha256"] == live["binding_sha256"] == digest(as_bytes(binding)), "epoch")
    require(binding["mesh_instance"] == start["mesh"] and binding["execution_authority"] is False
            and list(binding["identity"]["object_instances"].values()) == [str(start["obj"])], "instance")
    verify_host(root, plan, binding, wire, expected=total)
    facts = dict(calls=reply["calls"], native_reads=total, stations=0, hit_gap_mm=None,
                 bytes=record["bytes"], seconds=record["elapsed_s"], review_s=record["review_s"])
    if not n:
        return facts, reply

    src = obs["current"]
    mesh = arrays(src)
    cams = binding["cameras"]
    rays = {}
    for k, view in src["views"].items():
        cam, = [c for c in cams if c["world_camera"] == view["world_camera"] and c["scale"] == view["scale"]]
        rays[k] = Rays(mesh, view, cam["clip"])
    primary = 2 if job["profile"] else 0
    points = [r["point"] for r in profile["profile"]["stations"]] if primary else [profile["point"]]
    require(profile["point"] == points[primary] and points[primary]["pixel"] == obs["point"]["pixel"],
            "primary")
    if primary:
        path = obs["profile"]["front_path"]
        front = rays["front"]
        for face, pixel in trace_profile(mesh, src["views"]["front"], (front.near, front.far),
                [points[i]["pixel"] for i in (0,4)], points[2]["material_slot"], path):
            require(front.hit(pixel)["face"] == face, "bad_interval")
        facts["front_segments"] = len(path)
    gaps, hits = [], []
    for i, p in enumerate(points):
        call = [5,7,3,9,11][i] if primary else 3
        photo = json.loads(wire[call][1]["content"][0]["text"])["photo_ref"]
        request, block = wire[call+1]
        packet = json.loads(block["content"][0]["text"])
        require(request["params"]["arguments"]["photo_ref"] == photo
                and request["params"]["arguments"]["pixel"] == p["pixel"]
                and all(packet[k] == v for k, v in p.items()) and
                p["ordered_vertices"] == mesh["triangles"][p["triangle"]].tolist(), "station")
        for role, ray in rays.items():
            hit = ray.hit(p[role]["pixel"])
            require(hit and hit["face"] == p["triangle"]
                    and math.dist(hit["w"], p["barycentric"]) < 1e-7, "ray")
            gaps.extend([1000*math.dist(hit["world"], p["world_m"]), p[role]["native_hit_error_mm"]])
            if role == "front":
                hits.append(hit)
    facts.update(stations=len(points), hit_gap_mm=max(gaps))
    require(max(gaps) <= .008, "different_station")
    if "numbers" in reply:
        now = reply["numbers"]["current"]
        require(now["primary_index"] == primary and now["absolute_uncertainty_mm"] is None
                and now["stations"][primary]["offset_mm"] == 0, "unknown_precision")
        coordinate = int(now["image_axis"] == "y")
        pos = [hit["pixel"][coordinate] for hit in hits]
        depth = [1000 * hit["depth"] for hit in hits]
        for i, row in enumerate(now["stations"]):
            require(row["pixel"] == hits[i]["pixel"] and row["triangle"] == hits[i]["face"], "row")
            close(row["depth_mm"], depth[i])
            if primary:
                u = (pos[i]-pos[0])/(pos[-1]-pos[0])
                close(row["minus_chord_mm"], depth[i]-(1-u)*depth[0]-u*depth[-1])
            else:
                require(row["minus_chord_mm"] is None and now["span_mm"] is None, "invented_chord")
    if job["reference"]:
        compare(work, job, reply, src, mesh, cams, hits, facts)
    return facts, reply


def compare(work, job, reply, src, mesh, cams, hits, facts):
    """Recover differences from ordered native triangles and the measured first layer."""
    pair = job["reference"]
    scope = pair["scope"]
    study = read(work/"STUDY.json")
    no_authority(study)
    report = study["report"]
    num = reply.get("numbers")
    est = num["estimate"] if num else None
    ref = num["reference"] if num else None
    facts.update(stage=report["stage"], reason=study.get("reason"))
    if num:
        require(ref["reason"] == study.get("reason") == num["reason"]
                and (est is not None) == (study["candidate"] is not None)
                and study["trial_authorized"] is False, "study_status")
    srcs = unpack(unpack(pair["registration"])["input"])["sources"]
    if digest(as_bytes(scope)) != pair["scope_sha256"] or srcs["current"] != src:
        why = "different_current" if srcs["current"] != src else "missing_or_changed_scope"
        require(study["reason"] == why and ref["stations"] is None and est is None, "wrong_owner")
        return
    other = srcs["historical"]
    old_mesh = arrays(other)
    tri = mesh["triangles"]
    xyz, old = mesh["world"], old_mesh["world"]
    require(np.array_equal(xyz[:, :2], old[:, :2]) and np.array_equal(tri, old_mesh["triangles"])
            and scope["region"] == job["region"] and np.array_equal(
                np.array(src["views"]["front"]["world_camera"])[:3,:3], np.eye(3)), "pair")
    delta = 1000*(old[:,2]-xyz[:,2])
    ref_view = other["views"]["front"]
    cam, = [c for c in cams if c["world_camera"] == ref_view["world_camera"]]
    historical = Rays(old_mesh, ref_view, cam["clip"])
    signed = []
    for i, hit in enumerate(hits):
        j = hit["face"]
        side = historical.hit(hit["pixel"])
        require(side and side["face"] == j and math.dist(hit["w"], side["w"]) < 1e-7, "old_identity")
        gap = float((hit["depth"]-side["depth"])*1000)
        close(gap, hit["w"] @ delta[tri[j]])
        close(gap, report["stations"][i]["current_minus_old_mm"])
        if ref:
            row = ref["stations"][i]
            close(gap, row["current_minus_target_mm"])
            require(row["licensed_corners"] == len(set(tri[j]) & set(scope["licensed"])), "corners")
        signed.append(gap)
    primary = len(hits)//2
    facts.update(primary_error_mm=signed[primary], checked_pair_stations=len(hits))
    if "anchor" not in report:
        require(max(map(abs, signed)) <= .105 and est is None
                and study["reason"] == "no_supported_anchor", "missing_anchor")
        return
    anchor = int(np.argmax(np.abs(signed)))
    require(abs(signed[anchor]) > .105 and report["anchor"] == anchor, "anchor")
    ids, touched, adj = trace(tri, xyz, old, scope, study, direction=1 if signed[anchor] > 0 else -1)
    ext = project(xyz, tri, src["views"]["front"], scope, touched, ids)
    close(ext["outside_mm2"], report["outside_mm2"])
    if ref:
        close(ext["outside_mm2"], ref["projection"]["outside_mm2"])
    facts.update(anchor=anchor, outside_mm2=ext["outside_mm2"])
    if not study["candidate"] and study["reason"] == "footprint_leaves_box":
        require(ext["outside_mm2"] > 0 and scope["extent"] == "inside_box", "false_outside")
        return
    for name, coords in (("current_visibility", xyz), ("historical_visibility", old)):
        try:
            visible(coords, tri, cams, touched)
        except AssertionError as error:
            require(str(error) == "other first layer" and report["stage"] == name
                    and study["reason"] == "front_occluded" and est is None, "visibility")
            return
    mag = abs(delta[ids])
    max_ticks = math.floor(64*min(1., scope["peak_mm"]/max(mag), scope["total_mm"]/sum(mag)))
    if not study["candidate"]:
        require(max_ticks == 0 and study["reason"] == "no_scale_within_limits", "scale")
        return
    fraction = study["candidate"]["fraction"]
    require(0 < fraction * 64 <= max_ticks and fraction * 64 == int(fraction*64), "fraction")
    if not est:
        require(job["name"] == "default", "estimate_missing")
        return
    move = np.zeros(len(xyz))
    move[ids] = -fraction*delta[ids]
    require(not np.any(move[scope["held"]]) and not np.any(move[report["fixed_boundary"]])
            and len(ids) == est["moving_vertices"] and len(touched) == est["affected_faces"]
            and len(scope["held"]) == est["fixed_control_points"], "fixed_boundary")
    after = xyz.copy()
    after[:,2] -= move/1000
    bend = max(0., max(angles(after, tri, adj)-angles(xyz, tri, adj)))
    close(bend, est["max_added_bend_deg"], 1e-6)
    require(bend <= est["bend_limit_deg"] == 8., "bend_limit")
    before_measure = metric(old, xyz, tri, touched)
    after_measure = metric(old, after, tri, touched)
    for key, val in (("before_rms_mm", before_measure["rms_mm"]), ("after_rms_mm", after_measure["rms_mm"]),
                     ("before_excess_mm2", before_measure["beyond_105um_mm2"]),
                     ("remaining_max_mm", after_measure["max_mm"]),
                     ("remaining_excess_mm2", after_measure["beyond_105um_mm2"])):
        close(val, est[key])
    for i, hit in enumerate(hits):
        step = est["station_depth_change_mm"][i]
        remainder = est["station_remaining_mm"][i]
        if hit["face"] not in touched:
            require(step is None and remainder is None, "outside_station")
        else:
            displacement = hit["w"] @ move[tri[hit["face"]]]
            close(step, displacement)
            close(remainder, signed[i]+displacement)
    deficits = []
    for k, fn in (("peak_mm", max), ("total_mm", math.fsum)):
        minimum = fn(np.maximum(0., mag-.105))
        close(minimum, est["necessary_minimum"][k])
        close(scope[k], est["limits"][k])
        close(fn(abs(move)), est[k])
        require(fn(abs(move)) <= scope[k]+1e-9, "over_budget")
        close(max(0., minimum-scope[k]), est["shortfall"][k])
        if minimum > scope[k] + 1e-9:
            deficits.append(k)
    require(deficits == est["insufficient_limits"], "deficit")
    status = "within_reference_tolerance" if after_measure["max_mm"] <= .105 else (
             "partial_only_under_limits" if deficits else "outside_tolerance_feasibility_unknown")
    require(status == est["outcome"] and est["kind"] == "analytical_only", "outcome")
    facts.update(outcome=status, primary_step_mm=est["station_depth_change_mm"][primary],
                 primary_remaining_mm=est["station_remaining_mm"][primary], insufficient=deficits,
                 affected_faces=len(touched), max_added_bend_deg=est["max_added_bend_deg"])


def main(batch, expected, out):
    import time
    import traceback
    require(sys.flags.isolated and sys.dont_write_bytecode and out.is_absolute(), "isolated_audit")
    data = (batch/"plans"/"LOCK.json").read_bytes()
    require(digest(data) == expected, "plan_changed")
    plan = json.loads(data)
    out.mkdir()
    failed = []
    for name in plan["order"]:
        start = time.perf_counter()
        try:
            facts, _ = measurement(batch/"slots"/name, plan["jobs"][name])
            facts["verified_seconds"] = time.perf_counter()-start
            (out/(name+".json")).write_bytes(as_bytes(facts))
            print(name, "ok", round(facts["verified_seconds"], 3), flush=True)
        except Exception:
            failed.append(name)
            (out/(name+".log")).write_text(traceback.format_exc(), encoding="utf8")
            print(name, "failed", traceback.format_exc().splitlines()[-1], flush=True)
    require(not failed, failed)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]))
