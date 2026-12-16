"""Audit archived owner measurements and predictions without importing the plugin.

Only use on records made and controlled by the operator, with their original
pin paths. The baseline verifier reassembles actual image blocks for hashing.
"""
from io import BytesIO
from pathlib import Path
import json
import math
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_reference_surface_114"))
from audit_live import business
from check_acceptance import (as_bytes, check_seal, digest, fetch, MEASURE, no_authority,
                              Rays, read, require, unpack, verify_host)
from verify_scope import angles, close, metric, project, trace
from verify_section import verify


def number_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf8")


def load_arrays(pin):
    with np.load(BytesIO(fetch(pin)), allow_pickle=False) as data:
        return dict(data)


def rays_for(arrays, cameras, src):
    rays = {}
    for view, cfg in src["views"].items():
        cam, = [c for c in cameras if c["world_camera"] == cfg["world_camera"]
                and c["scale"] == cfg["scale"]]
        rays[view] = Rays(arrays, cfg, cam["clip"])
    return rays



def assisted_record(root, owner, job):
    from audit import check_rpc, MODE

    home = root/"workspace"/"m4_actual"
    stdout = read(home/"OWNER_STDOUT.json")
    require(not stdout["writes"] and not stdout["geometry_edit_authorized"], "output_authority")
    for role in ("seal","observation","live"):
        require(fetch(stdout[role]) == (home/(role.upper()+".json")).read_bytes(), "changed_receipt")
    seal, obs, live = (unpack(stdout[k]) for k in ("seal", "observation", "live"))
    for item in (seal, obs, live):
        no_authority(item)
    method = unpack(owner)
    fetch(method["reader"])
    unpack(method["installation"])
    reg = unpack(method["registration"])
    src, box = reg["current"], job["region"]
    require(seal["method"] == owner and all(seal[k] == stdout[k] for k in ("observation","live"))
            and obs["current"] == src and obs["request"] == {"region_xyxy_px": box}
            and obs["registration"] == seal["registration"] == method["registration"]
            and reg["schema"] == "m4.current_registration.v3" and live["selection"] == reg["region_xyxy_px"] == box
            and reg["focus_policy"] == job["mode"] == obs["work"]["policy"]
            and src["source"]["sha256"] == method["source_sha256"] == live["source"]["sha256"]
            and live["tool_calls"] == 2 and obs["status"] == seal["status"], "owner")
    for key in ("source", "native"):
        require(fetch(src[key]) == fetch(reg["files"][key]), "source")
    for view in ("front", "oblique"):
        require(fetch(src["views"][view]["file"]) == fetch(reg["files"]["views"][view]), "picture")
    require(unpack(reg["capture"])["pid"] == unpack(reg["closed"])["pid"] and
            unpack(reg["closed"])["returncode"] == 0, "generator")
    one, two = map(unpack, live["rpc"])
    picture = fetch(src["views"]["front"]["file"])
    issue = check_rpc(one, 1, {"mode": MODE}, picture)
    seq = read(root/"CHOICE.json")
    menu, decision = seq["menu"], seq["response"]
    require(issue["image_sha256"] == menu["image_sha256"] == seq["photo_sha256"] == digest(picture)
            and issue["menu"] == menu and menu["menu_id"] == decision["menu_id"]
            and menu["region_xyxy_px"] == box and len({k for row in menu["rows"] for k in row}) == 9, "menu")
    require(set(decision) == {"choice","menu_id"}, "decision")
    two_args = dict(mode=MODE, photo_ref=issue["photo_ref"], region_xyxy_px=box, **decision)
    focus = check_rpc(two, 2, two_args)
    require(live["selection_receipt"] == obs["work"]["selection"] == focus["selection"]
            and focus["photo_ref"] == issue["photo_ref"] and focus["region_xyxy_px"] == box
            and focus["point"] == obs["point"] and focus["status"] == obs["status"]
            and all(focus["selection"][k] == v for k,v in decision.items()), "selection")
    if job["selection"] == "skip":
        require(decision["choice"] == "skip" and obs["status"] == "unknown" and obs["point"] is None
                and focus["reason"] == obs["reason"] and "evidence_ref" not in focus
                and live["binding"] is live["binding_sha256"] is live["evidence_sha256"] is None
                and focus["selection"]["grid_xy"] is None and not obs["work"]["front_probes"], "skip")
    else:
        row, col = job["selection"]
        a,b,c,d = box
        x, y = 4+2*col, 4+2*row
        require(menu["rows"][row][col] == decision["choice"] and focus["selection"]["grid_xy"] == [x,y]
                and obs["status"] == "observed" and obs["work"]["front_probes"] == 5
                and focus["evidence_ref"] and
                focus["evidence_sha256"] == live["evidence_sha256"] == seal["observation"]["sha256"], "focus")
        for i, station in enumerate(obs["profile"]["stations"]):
            expected = [(26*a+(2*x+2*i-3)*(c-a))/26, (26*b+(2*y+1)*(d-b))/26]
            require(station["pixel"] == expected, "unexpected_probe")
    return obs,live


def verify_record(root, job_pin):
    job = unpack(job_pin)
    plan = read(root/"PLAN.json")
    require(plan["owner_plan_sha256"] == job_pin["sha256"], "owner_plan")
    for key in ("current", "fixture", "example", "entrypoint"):
        fetch(plan[key])
    require(unpack(plan["owner"])["installation"] == job["installation"], "installation")
    work = root/"workspace"
    reply = read(work/"REGION.json")
    if job["mode"] == "assisted_horizontal":
        obs, live = assisted_record(root, plan["owner"], job)
    else:
        obs, live = check_seal(work/"m4_actual", plan["owner"], job["region"])
    require(live["source"] == plan["current"] and live["host_port"] == read(root/"READY.json")["port"],
            "host")
    before = read(root/"BEFORE.json")
    after = read(root/"AFTER.json")
    end = read(root/"BLENDER_CLOSED.json")
    require(not before["dirty"] and not before["auto_save"] and end["exit_code"] == 0
            and before["pid"] == end["pid"] and not end["forced"]
            and "Blender quit" in (root/"BLENDER.log").read_text("utf8", errors="replace"), "session")
    require(not (work/"STATE.json").exists() and not any((work/"delivery").iterdir()), "unexpected_action")
    measured = read(work/"PROFILE.json")
    no_authority(reply)
    no_authority(measured)
    empty = obs["status"] == "unknown"
    calls = 0 if empty else 10 if job["profile"] else 2
    captures = 4 if empty else 5
    require(reply["calls"] == dict(m4=2, m6=calls) and read(work/"M6.json")["calls"] == calls
            and after == dict(before, requests=captures+calls), "traffic")
    wire = business(root, calls) if calls else {}
    if empty:
        require(not read(work/"M6.json")["records"] and not (work/"STUDY.json").exists()
                and not live["binding"] and not measured["point"] and obs["point"] is None, "empty")
        # No fifth receipt is issued on abstention. Inspect the four native reads directly.
        first = json.loads((root/"01/RX.bin").read_bytes())["result"]["result"]
        binding = json.loads(first.removeprefix("HUMAN_EYE_BLENDER_MCP:"))["result"]
    else:
        binding = live["binding"]
        require(measured["binding_sha256"] == live["binding_sha256"] == digest(as_bytes(binding)),
                "mixed_binding")
    require(binding["mesh_instance"] == before["mesh"] and binding["read_only"] is True
            and binding["execution_authority"] is False and
            list(binding["identity"]["object_instances"].values()) == [str(before["obj"])], "mesh_identity")
    verify_host(root, plan, binding, wire, expected=captures+calls)
    num = reply.get("numbers")
    require(job["numbers"] == (num is not None), "opt_in")
    if num is not None:
        no_authority(num)
        require(not num["trial_authorized"] and num["health"] == "unknown" and
                num["schema"] == "m6.surface_numbers.v1" and len(number_bytes(num)) <= 4096, "public_bounds")
        text = number_bytes(num).decode()
        blocked = ("source_sha256", "binding", "port", "session_id", "path", "photo_ref", "evidence_ref",
                   "world_m", "barycentric", "pixel_ref", "tool", "scope_sha256", "ordered_vertices")
        require(all('"'+key+'":' not in text for key in blocked) and ":\\" not in text, "private_data")
    elif (root/"NUMBERS.json").exists():
        raise ValueError("unexpected_numbers")
    if (root/"RESULT.json").exists():
        result = read(root/"RESULT.json")
        require(fetch(result["response"]) == (work/"REGION.json").read_bytes(), "receipt")
        if num is not None:
            packet = fetch(result["numbers"])
            require(json.loads(packet) == num and number_bytes(json.loads(packet)) == packet, "separate_summary")
    else:
        require(empty and root.name == "empty" and "changed_scene_or_unclean_exit" in
                (root.parent/"empty_log"/"OUTPUT.log").read_text("utf8"), "missing_result")
    facts = dict(calls=reply["calls"], host_requests=after["requests"], pid=before["pid"],
                 host_port=live["host_port"], elapsed=read(root.parent/(root.name+"_log")/"EXIT.json")["seconds"],
                 numeric_bytes=len(number_bytes(num)) if num else None, numbers_sha256=digest(packet) if num and (root/"RESULT.json").exists() else None,
                 writes=reply["writes"], closure=end["exit_code"], runner_result=(root/"RESULT.json").exists())
    if empty:
        require(num["status"] == "unknown" and num["reason"] == "no_confirmed_primary"
                and num["current"] is num["reference"] is num["estimate"] is None, "empty_projection")
        return facts, None
    src = obs["current"]
    arrays = load_arrays(src["native"])
    for name, arr in arrays.items():
        require(binding["arrays"][name] == dict(shape=list(arr.shape), dtype=arr.dtype.str,
                sha256=digest(arr.tobytes())), "native_array")
    cameras = binding["cameras"]
    rays = rays_for(arrays, cameras, src)
    line = obs["profile"]
    index = 2 if job["profile"] else 0
    parents = line["stations"] if index else [obs["point"]["front"]]
    if index:
        path = verify(arrays, src["views"]["front"], line, obs["point"]["material_slot"],
                      [rays["front"].near, rays["front"].far])
        visited = [rays["front"].hit(pt)["face"] for pt in path["midpoint_pixels"]]
        require(visited == line["front_path"], "interval_sequence")
        facts.update(path_triangles=len(visited))
    points = [p["point"] for p in measured["profile"]["stations"]] if index else [measured["point"]]
    require(measured["point"] == points[index] and points[index]["pixel"] == obs["point"]["pixel"]
            and len(points) == len(parents), "primary")
    # The first call pair addresses the primary, followed by the four other stations.
    errors, hits, coordinates = [], [], []
    for pos, (point, lead, rpc) in enumerate(zip(points, parents, [5,7,3,9,11] if index else [3], strict=True)):
        ticket = json.loads(wire[rpc][1]["content"][0]["text"])["photo_ref"]
        for j in (rpc, rpc+1):
            request, packet = wire[j]
            args = dict(op=MEASURE, session_id=plan["spec"]["session_id"])
            if j != rpc:
                args.update(photo_ref=ticket, pixel=point["pixel"])
            require(request["params"] == dict(name="human_eye_local_refine", arguments=args), "numeric_rpc")
            raw = json.loads(packet["content"][0]["text"])
            no_authority(raw)
            require(raw["binding_sha256"] == live["binding_sha256"], "binding")
        i = point["triangle"]
        require(i == lead["triangle"] and point["pixel"] == lead["pixel"] and
                all(v == raw[k] for k,v in point.items()) and
                point["ordered_vertices"] == arrays["triangles"][i].tolist() and
                point["loop_indices"] == arrays["triangle_loops"][i].tolist() and
                point["polygon"] == arrays["polygons"][i] and
                point["material_slot"] == arrays["material_slots"][i], "material")
        for role, ray in rays.items():
            hit = ray.hit(point[role]["pixel"])
            require(hit and hit["face"] == i and math.dist(hit["w"], point["barycentric"]) < 1.e-7, "hit")
            errors.extend([1000*math.dist(hit["world"], point["world_m"]), point[role]["native_hit_error_mm"]])
            if role == "front":
                hits.append(hit)
                coordinates.append(hit["pixel"][int(line["image_axis"] == "y")])
    require(max(errors) <= .008, "hit_disagreement")
    facts.update(stations=len(points), first_layers=2*len(points), max_hit_gap_mm=max(errors))
    if num is not None:
        verify_current(num, obs, rays["front"], points, parents, hits, coordinates, index, facts)
    return facts, (reply, job, arrays, obs, cameras, hits)


def verify_current(num, obs, ray, points, parents, hits, coords, primary, facts):
    c = num["current"]
    require(num["status"] == "measured" and c["primary_index"] == primary and
            num["positive_depth"] == "away_from_front_camera" and not num["chord_is_target"]
            and c["match_limit_mm"] == .008 and c["absolute_uncertainty_mm"] is None, "direction")
    require(c["region_xyxy_px"] == obs["request"]["region_xyxy_px"] and
            c["image_size_px"] == obs["current"]["views"]["front"]["full_resolution"], "box")
    close(c["mm_per_px"], ray.pitch*1000)
    close(c["primary_world_gap_mm"], 1000*math.dist(points[primary]["world_m"],obs["point"]["world_m"]))
    depths = np.array([hit["depth"] for hit in hits])*1000
    if primary:
        close(c["span_mm"], ray.pitch*(coords[-1]-coords[0])*1000)
        require(c["image_axis"] == obs["profile"]["image_axis"], "axis")
        peers = [q["depth_m"]*1000 for q in parents]
        chord = lambda z: z - np.interp(coords, [coords[0], coords[-1]], [z[0], z[-1]])
        delta, peer = chord(depths), chord(np.array(peers))
        close(max(abs(delta-peer)), c["chord_check"]["max_m4_m6_gap_mm"])
        facts["primary_chord_mm"] = delta[primary]
    else:
        require(c["span_mm"] is c["chord_check"] is c["image_axis"] is None, "no_chord")
    errors = []
    for i, (p, row) in enumerate(zip(points, c["stations"], strict=True)):
        require(row["index"] == i and row["pixel"] == p["pixel"] and row["triangle"] == p["triangle"], "station")
        close(row["offset_mm"], (coords[i]-coords[primary])*ray.pitch*1000)
        close(row["depth_mm"], depths[i])
        close(row["m4_depth_gap_mm"], abs(depths[i]-parents[i]["depth_m"]*1000))
        close(row["native_gap_mm"], max(p[k]["native_hit_error_mm"] for k in ("front", "oblique")))
        errors.append(abs(row["depth_mm"]-depths[i]))
        if primary:
            close(row["minus_chord_mm"], delta[i])
        else:
            require(row["minus_chord_mm"] is None, "fabricated_chord")
    facts["max_depth_report_error_mm"] = max(errors)


def verify_neighbourhood(root, context, facts):
    """Reconstruct 36 pairs of first intersections per complete station and refit via QR."""
    from audit_rings import fit
    reply, job, arrays, obs, cameras, hits = context
    rays = rays_for(arrays, cameras, obs["current"])
    box = job["region"]
    stations = read(root/"workspace"/"CONTEXT.json")["stations"]
    peak, fits = 0., 0
    for station, hit in zip(stations, hits, strict=True):
        u,v = hit["pixel"]
        radius = min(3.5*min(box[2]-box[0],box[3]-box[1])/13,
                     .999*min(u-box[0], v-box[1], box[2]-u, box[3]-v))
        close(radius, station["radius_px"])
        close(radius*rays["front"].pitch*1000, station["radius_mm"])
        radial, depths = [], []
        for i, row in enumerate(station["samples"]):
            r,k = divmod(i, 12)
            a = math.radians(7.5 + 15*r + 30*k)
            x,y = (r+2)*math.cos(a)/4, (r+2)*math.sin(a)/4
            loc = [u+x*radius, v+y*radius]
            front = rays["front"].hit(loc)
            side = rays["oblique"].hit(row["oblique_pixel"])
            require(front and side and front["face"] == side["face"] == row["triangle"]
                    and math.dist(front["world"],side["world"]) < 1.e-10 and
                    math.dist(loc,row["pixel"]) < 1.e-9, "neighbourhood")
            close(front["depth"]*1000, row["depth_mm"], 1.e-7)
            close(side["depth"]*1000*np.linalg.norm(rays["oblique"].direction), row["oblique_depth_mm"], 1.e-7)
            radial.append([x,y])
            depths.append(front["depth"]*1000)
        require(len(depths) == 36, "incomplete_fixture")
        peak = max(peak, fit(radial, depths, hit["depth"]*1000, station))
        fits += 8
    if "numbers" in reply:
        c = reply["numbers"]["current"]
        primary = stations[c["primary_index"]]
        summary = c["primary_fit"]
        close(summary["heldout_quadrant_p90_mm"], primary["heldout_p90_mm"]["quadrant"])
        close(summary["review_threshold_mm"], primary["threshold_mm"])
        close(summary["minus_local_fit_mm"], primary["centre_minus_fit_mm"])
        close(summary["radius_mm"], primary["radius_mm"])
        require(summary["status"] == primary["status"], "fit_status")
    facts.update(ring_rays=sum(ray.count for ray in rays.values()), qr_fits=fits, max_fit_error_mm=peak)


def historical_intersection(rays, hit, old, corners):
    point = hit["w"] @ old[corners]
    for ray in rays.values():
        u, v, _ = np.linalg.solve(np.column_stack((ray.axis, ray.direction)), point-ray.t)
        again = ray.hit([ray.centre+u/ray.pitch, ray.centre-v/ray.pitch])
        require(again and again["face"] == hit["face"] and
                math.dist(again["world"],point) < 1.e-10, "old_first_layer")
    return 1000*(point[2]-hit["world"][2])


def obstruction(ray, tri):
    # Independent witness through a sub-pixel obstacle, away from all five probes.
    x = ray.centre+5.276/(1000*ray.pitch)
    y = ray.centre-1.51/(1000*ray.pitch)
    hit = ray.hit([x,y])
    require(hit is not None, "obstacle_ray")
    return bool(hit["face"] == len(tri)-1 and hit["world"][2] > .005)


def verify_scope(root, context, facts, proofs):
    from verify_scope import visible, face_data
    reply, job, arrays, obs, cameras, hits = context
    n, pair = reply.get("numbers"), job["reference"]
    if not pair:
        require(n["reference"] is n["estimate"] is None and n["reason"] == "no_designated_reference",
                "no_history")
        return
    s = read(root/"workspace"/"STUDY.json")
    r = s["report"]
    no_authority(s)
    success = s["status"] == "bounded_estimate"
    facts.update(stage=r["stage"], reason=s.get("reason"), bounded=success)
    ref = None
    if n:
        ref = n["reference"]
        require(n["reason"] == s.get("reason") == ref["reason"] and ref["stage"] == r["stage"] and
                ref["status"] == s["status"] and (n["estimate"] is not None) == success, "status")
    scope = pair["scope"]
    if digest(as_bytes(scope)) != pair["scope_sha256"]:
        require(not success and ref["stations"] is None and
                s["reason"] == "missing_or_changed_scope", "bad_scope")
        return
    registration = unpack(pair["registration"])
    pack = unpack(registration["input"])
    require(pack["sources"]["current"] == obs["current"] and
            scope["region"] == job["region"] and scope["pair_sha256"] == pack["pair"]["sha256"] == pair["intent"]["provenance"]
            and unpack(pack["pair"])["cases"]["registered"]["sources"] == pack["sources"],
            "scope_sources")
    past = pack["sources"]["historical"]
    history = load_arrays(past["native"])
    tri, xyz, old = arrays["triangles"], arrays["world"], history["world"]
    require(np.array_equal(tri,history["triangles"]) and np.array_equal(xyz[:,:2],old[:,:2]), "correspondence")
    rays = rays_for(history, cameras, past)
    deltas = []
    for i, (point,row) in enumerate(zip(hits, r["stations"], strict=True)):
        corners = tri[point["face"]]
        delta = historical_intersection(rays, point, old, corners)
        require(row["index"] == i and row["triangle"] == point["face"] and
                row["matched_corners"] == len(set(corners).intersection(scope["licensed"])), "matching")
        close(delta, row["current_minus_old_mm"])
        if ref:
            item = ref["stations"][i]
            close(item["current_minus_target_mm"],delta)
            require(item["licensed_corners"] == row["matched_corners"] and
                    item["index"] == i and item["reason"] == row["reason"], "station_status")
        deltas.append(delta)
    facts.update(target_difference_mm=deltas, old_rays=2*len(deltas))
    if not any(abs(d) > .105 for d in deltas):
        require(not success and s["reason"] == "no_supported_anchor", "anchor")
        return
    anchor = int(np.argmax(np.abs(deltas)))
    require(r["anchor"] == anchor and (not ref or ref["anchor_index"] == anchor), "anchor")
    sign = 1 if deltas[anchor] > 0 else -1
    ids, touched, edges = trace(tri, xyz, old, scope, s, sign)
    area = project(xyz, tri, obs["current"]["views"]["front"], scope, touched, ids)
    for k in ("outside_vertices", "extended_faces"):
        require(area[k] == r[k] and (not ref or len(area[k]) == ref["projection"][k]), "extent")
    for k in ("outside_mm2", "projected_mm2"):
        close(area[k], r[k])
        if ref:
            close(area[k], ref["projection"][k])
    facts.update(outside_mm2=area["outside_mm2"], projected_mm2=area["projected_mm2"])
    if area["outside_mm2"] and scope["extent"] == "inside_box":
        require(not success and s["reason"] == "footprint_leaves_box", "strict_extent")
        return
    if root.name in ("front", "old_front", "rear"):
        blocked = [obstruction(rays_for(arrays,cameras,obs["current"])["front"],tri),
                   obstruction(rays["front"],tri)]
        require(blocked == [root.name == "front",root.name == "old_front"], "foreground")
        facts.update(obstacle_current_old=blocked)
        if any(blocked):
            require(not success and s["reason"] == "front_occluded" and r["stage"] ==
                    ("current_visibility" if blocked[0] else "historical_visibility"), "missed_foreground")
            return
    required = abs((old[ids,2]-xyz[ids,2])*1000)
    t = math.floor(64*min(1., scope["peak_mm"]/max(required), scope["total_mm"]/math.fsum(required)))/64
    if not t:
        require(not success and s["reason"] == "no_scale_within_limits", "infeasible")
        return
    require(success and t == s["candidate"]["fraction"], "scale")
    end = xyz.copy()
    end[ids] += t*(old[ids]-xyz[ids])
    shifts = np.linalg.norm(1000*(end-xyz), axis=1)
    require(set(np.flatnonzero(shifts)) == set(ids) and
            np.max(shifts[scope["held"]]) == np.max(shifts[r["fixed_boundary"]]) == 0., "fixed")
    normals = [face_data(world,tri[touched])[0] for world in (xyz,end)]
    require(np.min((normals[0]*normals[1]).sum(axis=1))>0., "flip")
    turns = angles(end,tri,edges)-angles(xyz,tri,edges)
    require(max(turns) <= 8., "bend")
    before, after = (metric(old,v,tri,touched) for v in (xyz,end))
    require(after["rms_mm"] < before["rms_mm"], "residual")
    facts.update(fraction=t,peak_mm=max(shifts),total_mm=math.fsum(shifts), max_added_deg=max(turns),
                 before_mm=before["rms_mm"],after_mm=after["rms_mm"], affected_faces=len(touched))
    checks = []
    for world in (xyz,old,end):
        key = digest(world.tobytes()+tri.tobytes()+as_bytes([touched,cameras]))
        if key not in proofs:
            proofs[key] = visible(world,tri,cameras,touched)
        checks.append(key)
    facts["visibility_proofs"] = checks
    if not n:
        require("sample_projection" not in r, "legacy_report")
        return
    e = n["estimate"]
    require(e["kind"] == "analytical_only" and e["fraction"] == t and
            e["direction"] == ("toward_front_camera" if sign > 0 else "away_from_front_camera"),
            "direction")
    require(e["affected_faces"] == len(touched) and e["moving_vertices"] == len(ids)
            and e["fixed_boundary_vertices"] == len(r["fixed_boundary"])
            and e["fixed_vertices"] == len(set(tri[touched].ravel()).difference(ids))
            and e["allowed_vertices"] == len(scope["licensed"]) and e["fixed_control_points"] == len(scope["held"])
            and e["repeat_mm"] == scope["repeat_mm"] and e["max_radius_mm"] == scope["radius_mm"], "scope")
    for field, expected in [
        ("before_rms_mm", before["rms_mm"]), ("after_rms_mm", after["rms_mm"]),
        ("before_excess_mm2", before["beyond_105um_mm2"]), ("remaining_excess_mm2", after["beyond_105um_mm2"]),
        ("remaining_max_mm", after["max_mm"]), ("max_added_bend_deg", max(turns)),
        ("boundary_length_mm", r["boundary_mm"]), ("max_boundary_gap_mm", r["max_boundary_change_mm"]),
        ("peak_mm", max(shifts)), ("total_mm", math.fsum(shifts)),
    ]:
        close(e[field], expected)
    lower = [max(0,v-.105) for v in required]
    blocked = []
    for key, value in (("peak_mm",max(lower)), ("total_mm",math.fsum(lower))):
        close(e["limits"][key], scope[key])
        close(e["necessary_minimum"][key], value)
        close(e["shortfall"][key], max(0,value-scope[key]))
        if value > scope[key]+1.e-9:
            blocked.append(key)
    require(e["insufficient_limits"] == blocked and
            e["outcome"] == ("partial_only_under_limits" if blocked else "within_reference_tolerance"),
            "limit_classification")
    err, naive = [], []
    for p,d,pred,remaining in zip(hits,deltas,e["station_depth_change_mm"],e["station_remaining_mm"],strict=True):
        if p["face"] not in touched:
            require(pred is remaining is None, "no_extrapolation")
            continue
        # Re-intersect the independently constructed end mesh, retaining the input camera ray.
        model = dict(arrays,world=end)
        hit = rays_for(model, cameras, obs["current"])["front"].hit(p["pixel"])
        require(hit and hit["face"] == p["face"], "end_face")
        actual = (hit["depth"]-p["depth"])*1000
        err.extend([abs(actual-pred), abs(d+actual-remaining)])
        close(pred,actual)
        close(remaining,d+actual)
        naive.append(abs(actual+t*d))
    facts.update(max_projection_error_mm=max(err), fixed_corner_effect_mm=max(naive))


def combined(folder, live_dir, key, proofs):
    lock = folder/"LOCK.json"
    require(digest(lock.read_bytes()) == key, "plan_digest")
    specs = read(lock)
    rows, replies = {}, {}
    for name in specs["order"]:
        start = time.perf_counter()
        case = live_dir/name
        facts, context = verify_record(case, specs["jobs"][name])
        replies[name] = read(case/"workspace"/"REGION.json")
        if context:
            verify_neighbourhood(case,context,facts)
            verify_scope(case,context,facts,proofs)
        rows[name] = facts
        print(live_dir.name, name, facts.get("stage","-"), round(time.perf_counter()-start,3), flush=True)
    totals = dict(sessions=len(rows), reference_checks=sum("stage" in row for row in rows.values()),
                  m4_calls=sum(r["calls"]["m4"] for r in rows.values()),
                  m6_calls=sum(r["calls"]["m6"] for r in rows.values()),
                  delivered=sum(r["numeric_bytes"] is not None for r in rows.values()),
                  max_bytes=max(r["numeric_bytes"] or 0 for r in rows.values()),
                  predictions=sum(r.get("bounded", False) and r["numeric_bytes"] is not None for r in rows.values()),
                  accumulated_seconds=sum(r["elapsed"] for r in rows.values()))
    for field in ("writes","host_requests","stations","first_layers","ring_rays","old_rays","qr_fits","path_triangles"):
        totals[field] = sum(r.get(field,0) for r in rows.values())
    for field in ("max_hit_gap_mm","max_depth_report_error_mm","max_fit_error_mm",
                  "max_projection_error_mm","fixed_corner_effect_mm"):
        totals[field] = max(r.get(field,0.) for r in rows.values())
    return rows, replies, totals


def run(out, primary_folder, primary_key, primary_path, pilot_folder=None, pilot_key=None, pilot_path=None):
    out.mkdir(exist_ok=False)
    proofs = {}
    rows, replies, totals = combined(primary_folder, primary_path, primary_key, proofs)
    assisted, pilot, assisted_totals = {}, {}, {}
    if pilot_folder:
        assisted, pilot, assisted_totals = combined(pilot_folder, pilot_path, pilot_key, proofs)
    require(set(replies["toward"]) == set(replies["default"]) | {"numbers"} and
            all(replies["toward"][k] == v for k,v in replies["default"].items() if not k.endswith("_seconds")),
            "legacy")
    n = {k:v["numbers"] for k,v in replies.items() if "numbers" in v}
    require(n["toward"]["current"] == n["away"]["current"] == n["current"]["current"] and
            n["toward"]["estimate"]["station_depth_change_mm"][2] < 0 <
            n["away"]["estimate"]["station_depth_change_mm"][2] and
            n["toward"] == n["rear"] and n["material"]["current"] == n["strict"]["current"],
            "counterfactual")
    if pilot:
        for k in ("current", "toward", "away"):
            require(assisted[k]["numbers_sha256"] == rows[k]["numbers_sha256"], "menu_difference")
        require(pilot["skip"]["calls"]["m6"] == 0 and pilot["skip"]["numbers"] == n["empty"] and
                pilot["offset"]["numbers"]["current"]["stations"][2]["pixel"] != [320,320], "choice")
        require(len({read(pilot_path/k/"CHOICE.json")["menu"]["menu_id"] for k in pilot}) == len(pilot),
                "reused_menu")
    def save(name, val):
        with (out/name).open("xb") as dst:
            dst.write(json.dumps(val,sort_keys=True,indent=2,allow_nan=False).encode()+b"\n")
    save("CHECKED.json",dict(primary=rows,assisted=assisted,visible=proofs))
    summary = dict(primary=totals, assisted=assisted_totals, distinct_surface_checks=len(proofs),
                   matched_summaries=["current","toward","away"] if pilot else [])
    save("SUMMARY.json", summary)
    print(json.dumps(summary,sort_keys=True))


if __name__ == "__main__":
    require(len(sys.argv) in (5, 8) and sys.flags.isolated and sys.dont_write_bytecode,
            "python -IB verify_records.py NEW_OUT PLANS SHA LIVE ASSISTED_PLANS SHA JOINT_LIVE")
    out, plans, key, live, *joint = sys.argv[1:]
    extra = [Path(joint[0]),joint[1],Path(joint[2])] if joint else []
    run(Path(out),Path(plans),key,Path(live),*extra)
