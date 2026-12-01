"""Verify the archived 028 experiment and test one halfway stroke without writing geometry."""
import argparse
import ast
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "m6_joint_refine_target_027_review"),
                str(HERE.parent / "m6_sparse_refine_target_026_review")]
from audit import arrays, checked, mark_equations
from model_calls import client, jsonl, native_state, production
from verify_delivery import blob_id, git, hash_file, read, trees

RAW = Path("D:/HumanEye/runs/M6-PLUGIN-GUIDED-REFINE-ACTIONS-028")
NATIVE = Path("D:/HumanEye/runs/M6-PLUGIN-SPARSE-REFINE-TARGET-026")
INPUT_MESHES = {
    "holdout": {"path": str(NATIVE/"fixture_026a/truth_private/holdout/reopen_input/NATIVE.npz"),
                "bytes": 1177874, "sha256": "d124c41bb37f882c16e78a5bd5cfb456400a0ef64893839094bd4cc4cbfba246"},
    "new_config": {"path": str(NATIVE/"fixture_026_face_d/truth_private/face/reopen_input/NATIVE.npz"),
                   "bytes": 1979059, "sha256": "dc9481fdcbe5d03ed692fbc721e148766ee6d3fa7f829a728e23f01764eb5a5a"},
}
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
FOLDER = "verification/m6_plugin_guided_refine_actions_028"
PARENT = "cab27dad33909b24127739fe3fbff6e84ae4c691"
A = "982a3b96a82f9fc1eca89351c7e9773cc156b1f6"
B = "9e91f6fab6fd4dbc16e5764859255a0e5c47134c"
DELIVERY = "04db0c967edeb46de95fe7f15bd1ab0739bb8321"
INVENTORY = "0c8aad9bf158b303424ad28d471c39e12c629861e160979c8871e5ad4ab0d92e"


def verify_sources():
    e = read(REPO / FOLDER / "EVIDENCE.json")
    index = checked(e["inventory"])
    assert index == RAW / "RAW_INVENTORY.json" and hash_file(index) == INVENTORY
    manifest = read(index)
    paths = {checked(row) for row in manifest["files"]}
    size = sum(row["bytes"] for row in manifest["files"])
    assert paths == {(RAW / r["relative"]).resolve() for r in manifest["files"]}
    assert all(p.is_relative_to(RAW) for p in paths)
    assert len(paths) == manifest["entries"] == 2923 and size == manifest["file_bytes"]
    assert all(checked(pin) == RAW / name and RAW / name in paths for name, pin in e["primary_evidence"].items())
    assert e["parent"] == PARENT
    for commit, parent in [(DELIVERY, B), (B, PARENT), (PARENT, A)]:
        assert git(REPO, "rev-parse", commit + "^").decode().strip() == parent
    tracked = trees(REPO, DELIVERY)
    for row in e["source_files"]:
        assert tracked[FOLDER + "/" + row["relative"]] == blob_id(checked(row).read_bytes())
    delta = git(REPO, "diff", "--name-only", B, DELIVERY).decode().splitlines()
    assert all(p.startswith(FOLDER+"/") and tracked[p] == blob_id((REPO/p).read_bytes()) for p in delta)
    versions = {}
    for arm, commit in [("original", A), ("candidate", B)]:
        info = read(RAW / arm / "PRODUCT.json")
        identity = info["product"]["identity"]
        tracked = trees(REPO, commit)
        assert info["commit"] == info["product"]["commit"] == commit
        with tarfile.open(checked(info["archive"])) as archive:
            for item in identity["source_files"]:
                path = item["path"]
                data = archive.extractfile(path).read()
                assert sha256(data).hexdigest() == item["sha256"] and tracked[path] == blob_id(data)
                assert data == (RAW / arm / "src" / path).read_bytes()
        versions[arm] = {"commit": commit, "files": len(identity["source_files"]), "identity": identity["source_sha256"]}
    assert versions["candidate"]["identity"] == "74dde640b41abfd5991bfb9e3d8c42989f9eea2cbf8948b0787fcc3d709b13f0"
    return {"inventory_sha256": INVENTORY, "files": len(paths), "bytes": size, "source": versions}


def exposed_action(slot, turn, action):
    # The far end of a long observation can be clipped. Decode only the complete first action object.
    for msg in jsonl(slot / "app_protocol/RX.jsonl"):
        p = msg.get("params") or {}
        if msg.get("method") != "rawResponseItem/completed" or p.get("turnId") != turn:
            continue
        output = (p.get("item") or {}).get("output")
        blocks = [{"text": output}] if isinstance(output, str) else output
        for block in blocks or []:
            text = block.get("text", "")
            if not text.startswith('{"guided_refine"') or '"next_actions":' not in text:
                continue
            value, _ = json.JSONDecoder().raw_decode(text.split('"next_actions":', 1)[1].lstrip())
            if value.get("bind") == action:
                return True
    return False


def model_slots():
    reported = read(RAW / "MODEL_RESULT.json")
    slots, prompts, measures, refusals = {}, {}, {}, {}
    used_pids = set()
    for sid, case in [("s01","holdout"), ("s02","holdout"), ("s03","new_config"), ("s04","new_config"), ("s05","no_target")]:
        slot = RAW / "runtime/formal_001" / sid
        actual = read(slot / "RESULT.json")
        row = reported["slots"][sid]
        turn = read(slot / "turn_1/TURN.json")
        tx, = [msg["params"] for msg in jsonl(slot/"app_protocol/TX.jsonl") if msg.get("method") == "turn/start"]
        prompts[sid] = {key:tx[key] for key in ("input","model","effort")}
        calls, sent_images, raw_metadata = production(slot)
        visible, images, metadata, terminal, usage = client(slot, turn["turn_id"])
        assert sorted(raw_metadata.values()) == [-32601]*len(raw_metadata)
        assert all("-32601" in e["message"] for _,e in metadata)
        assert terminal[0] == "completed" and usage == row["actual_last_usage"]
        assert [(x["name"], x["args"]) for x in calls] == visible
        assert Counter(sent_images) == Counter(images) and all(d==(512,512) for _,d in images)
        assert read(slot/"ACTUAL_DELIVERY.json")["status"] == "no_saved_draft"
        assert native_state(slot,"BEFORE") == native_state(slot,"AFTER")
        assert actual["observed_turn_submissions"] == 1 and actual["app_close"]["readers_joined"]
        gui = actual["gui_close"]
        assert gui["process_reaped"] and gui["exit_code"] == 0 and gui["pid"] not in used_pids
        used_pids.add(gui["pid"])
        tri = 14244 if case == "new_config" else 37742
        region = next(i for i in calls if i["name"]=="human_eye_scene_observe" and
                      i["body"].get("region_ref",{}).get("source_triangle_indices")==[tri])
        bound = next((i for i in calls if i["body"].get("status")=="bound"),None)
        measure = next((i for i in calls if i["args"].get("op")=="measure_sparse" and i["body"].get("status")=="measured"),None)
        def seconds(r):
            return None if r is None else (r["back"]-turn["posted_ns"])/1e9
        times = {"region": seconds(region), "bind": seconds(bound), "measure": seconds(measure)}
        for key, name in [("region","first_correct_region_ms"),("bind","first_legal_bind_ms"),("measure","first_measurement_ms")]:
            stamp = row["first_milestones"][name]
            assert (times[key] is None and stamp is None) or abs(times[key]*1000-stamp) < 1.e-5
        previews = [i for i in calls if i["args"].get("op")=="preview"]
        assert all(i["body"].get("status")!="previewed" for i in previews)
        detail = {}
        if row["arm"]=="B":
            action = region["body"]["next_actions"]["bind"]
            assert exposed_action(slot,turn["turn_id"],action)
            if measure:
                assert bound and bound["args"] == action["arguments"] and bound["name"] == action["tool"]
                assert measure["args"]["allowed_strengths"] == ["light"] and not previews
                body = measure["body"]
                f = body["strength_feasibility"]
                assert f["authorized_strengths"] == ["light","moderate"] and f["considered_strengths"] == ["light"]
                assert f["trial_attempts_remaining"]==2 and not body["next_actions"]
                assert not body["wrote_shape_key"] and body["target_evidence"]["status"]=="qualified"
                o, = f["options"]
                detail = {"selected_strengths": f["considered_strengths"], "light_status":o["status"],
                          "light_reason":o["reason"], "read_only_solves":f["solver_calls"]}
                measures[case] = body
            else:
                assert sid == "s05" and not bound and len(calls)==1
        else:
            assert [r["args"]["strength"] for r in previews if r["body"].get("status")=="no_repair"] == ["light"]
            refusals[case] = next(r["body"]["surface_estimate"] for r in previews if r["body"].get("status")=="no_repair")
        slots[sid] = {"arm":row["arm"],"case":case, "times_s":times,"calls":len(calls), "returned_images":len(images),
                      "previews_accepted":0,"files":0,"final_s":(turn["final_ns"]-turn["posted_ns"])/1e9,
                      "bind_action_exposed":row["arm"]=="B","unchanged":True, **detail, "usage":usage}
    assert prompts["s01"]==prompts["s02"] and prompts["s03"]==prompts["s04"]
    for k in ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens"):
        assert sum(s["usage"][k] for s in slots.values()) == reported["actual_last_usage_total"][k]
    paired = {}
    for a,b in [("s01","s02"),("s04","s03")]:
        x,y=slots[a]["times_s"],slots[b]["times_s"]
        paired[slots[a]["case"]] = {"earlier_bind_s":x["bind"]-y["bind"],"earlier_measure_s":x["measure"]-y["measure"],
            "region_to_bind_s":[x["bind"]-x["region"],y["bind"]-y["region"]],
            "region_to_measure_s":[x["measure"]-x["region"],y["measure"]-y["region"]]}
    return {"results":slots,"pairs":paired,"batch_s":reported["whole_batch_ns"]/1e9}, measures, refusals


def verify_engineering():
    result = read(RAW/"ENGINEERING_RESULT.json")
    paths = {case:checked(row["result"]).parent for case,row in result["live"]["B"].items()}
    old = read(RAW/"intake/BIND_027.json")["calls"]
    replayed = 0
    for case,historical in old.items():
        rows = read(paths[case]/"ARCHIVED_BIND_REPLAY.json")["results"]
        assert len(rows) == len(historical)
        for actual,h in zip(rows,historical,strict=True):
            retry = read(checked(actual["receipt"]))
            if actual["current"] != actual["old"]:
                # This historical wrong face could not be rebound to the new host.
                assert (case,actual["old_call_number"]) == ("holdout",9)
                assert actual["old"].endswith("approved_source_face_mismatch")
                assert actual["current"] == "source_region_ref_document_epoch_changed"
                assert retry["error"] and not retry["body"].get("next_actions")
            assert retry["args"]["op"] == "bind"
            for key in ("layer","protect","goal","target_id"):
                assert retry["args"].get(key)==h["parameters"].get(key)
        replayed+=len(rows)
    assert replayed==18
    for case in ("holdout","new_config"):
        folder=paths[case]
        first=read(checked(read(folder/"ARCHIVED_BIND_REPLAY.json")["results"][0]["receipt"]))
        action=first["body"]["next_actions"]["bind"]
        follow=read(folder/"ARCHIVED_BIND_LEGAL_FOLLOW.json")
        assert follow["args"]==action["arguments"] and follow["body"]["status"]=="bound"
        assert read(folder/"EXPIRED_DRAFT_READ.json")["error"]
    folder = paths["holdout"]
    for fname in ["WRONG_SURFACE_OBSERVE","BROAD_SURFACE_OBSERVE","OTHER_OBJECT_OBSERVE","WRONG_FACE",
                  "CROSS_SESSION","IMAGE_IS_NOT_GEOMETRY","READ_ONLY_SESSION_OBSERVE"]:
        record = read(folder/(fname+".json"))
        assert "bind" not in record.get("body",record).get("next_actions",{})
    assert "trial_attempt_limit_reached" in read(folder/"THIRD_TRIAL.json")["body"]["error"]
    for case in ("conflict","no_target"):
        body=read(paths[case]/"MEASURE_1.json")["body"]
        assert body["status"]=="insufficient_evidence" and not body["next_actions"] and not body["wrote_shape_key"]
    assert read(paths["external_edit"]/"STALE_PREVIEW_ACTION.json")["error"]
    assert not read(paths["external_edit"]/"STALE_BIND_RECOVERY.json")["body"].get("next_actions")
    limited=read(paths["light_only"]/"MEASURE_1.json")["body"]
    assert [o["strength"] for o in limited["strength_feasibility"]["options"]]==["light"]
    for key,n in [("qualification",5),("metadata",2)]:
        control=read(checked(result[key]))
        assert len(control["slots"])==n and all(s["status"]=="pass" for s in control["slots"])
    files={}
    for case in ("holdout","new_config"):
        signatures=[]
        for arm in ("A","B"):
            delivery=read(checked(result["live"][arm][case]["result"]))
            folder=Path(delivery["stage"]["path"]).parent
            stage=read(checked(delivery["stage"]))
            actual=read(checked(delivery["reopen"]))
            assert checked(delivery["delivery"]).is_file()
            assert actual["saved_file"]["sha256"]==delivery["delivery"]["sha256"]
            rb=actual["verification"]["readback"]
            assert rb["pid"]!=actual["save_receipt"]["saved_host_pid"] and all(rb["checks"].values())
            assert stage["preview"]["shape_key_coordinate_sha256"]==rb["shape_key_coordinate_sha256"]
            assert stage["preview"]["evaluated_geometry_sha256"]==rb["restored_geometry_sha256"]
            signatures.append(rb["shape_key_coordinate_sha256"])
            guards=stage["review"]["checks"]
            geometry=guards["contact_and_face_orientation"]
            assert guards["status"]=="pass" and guards["outside_support_changes"]==0
            assert guards["hard_position_changes"]=={"lower_lid":0,"contralateral_eye":0}
            assert geometry["contacts"]["completed"] and not any(geometry["contacts"][k] for k in
                        ("new_penetration_count","new_boundary_touch_count","unknown_pair_count"))
            assert not geometry["flips"]["fail_count"] and not geometry["flips"]["unknown_count"]
            for role,img in stage["view"]["images"].items():
                raw=checked(img["file"]).read_bytes()
                assert raw[:8]==b"\x89PNG\r\n\x1a\n" and struct.unpack(">II",raw[16:24])==(img["width"],img["height"])
                assert sha256(raw).hexdigest()==img["sha256"]
                key="base_geometry_sha256" if role.endswith("before") else "evaluated_geometry_sha256"
                assert img["evaluated_geometry_sha256"]==stage["preview"][key]
            assert len(stage["view"]["images"])==6
            if arm=="B":
                opts=read(folder/"MEASURE_1.json")["body"]["strength_feasibility"]["options"]
                assert opts[1]["projected_shape_key_coordinate_sha256"]==signatures[-1]
                files[case]={"shape_key_sha256":signatures[-1],"peak_mm":opts[1]["maximum_displacement_mm"],
                             "sum_mm":opts[1]["total_displacement_mm"],"native_reopen_pid":rb["pid"],
                             "pngs":len(stage["view"]["images"]),"guard":guards["status"]}
        assert signatures[0]==signatures[1]
    return {"real_bind_replays":replayed,"app_preflights":5,"files":files}, paths


def face_full_certificate(grid, points, axis, metres, light, reserve, slope, actual):
    """Include the unchanged 027 brush outside the two disjoint source faces."""
    assert np.array_equal(axis,[0,0,1]) and np.array_equal(grid["matrix"],np.eye(4))
    caps = light["peak_displacement_cap_mm"]
    rows = np.array([p["vertices"] for p in points])
    bary = np.array([p["barycentric"] for p in points])
    vertices = np.unique(rows)
    assert len(vertices) == rows.size == 6 and np.min(bary) > 0
    brush = grid["weights"]
    active = brush > 0
    unit_reserve = reserve / 1000
    target = np.maximum(0, np.array([p["interval_mm"][0] for p in points])/1000 - unit_reserve)
    samples = np.einsum("ij,ijk->ik",bary,grid["world"][rows])
    target_amplitude = target / (bary * brush[rows]).sum(axis=1)
    distance_sq = np.sum((grid["world"][active,None] - samples[None])**2, axis=2) * metres**2
    influence = 1 / (distance_sq + unit_reserve**2)
    prior = np.zeros_like(brush)
    prior[active] = np.minimum(brush[active]*(influence @ target_amplitude)/influence.sum(axis=1),
                               caps/1000-unit_reserve)
    shrink = np.ones_like(prior)
    for ids, coeff, goal in zip(rows,bary,target,strict=True):
        requested = coeff @ prior[ids]
        if requested > goal:
            np.minimum.at(shrink, ids, goal/requested)
    prior *= shrink
    # Independently propagate the edge ceilings to their fixed point using simultaneous relaxations.
    i,j=grid["edges"].T
    bound=np.maximum(0, np.maximum(grid["edge_lengths_m"],1e-12)*slope - 2*unit_reserve)
    for _ in range(int(active.sum())+1):
        previous = prior.copy()
        np.minimum.at(prior, i, previous[j]+bound)
        np.minimum.at(prior, j, previous[i]+bound)
        if np.array_equal(previous,prior):
            break
    else:
        raise AssertionError("Edge ceilings did not converge")
    available = caps/1000*brush.sum()-unit_reserve*np.count_nonzero(prior)
    prior *= min(1,available/prior.sum())
    log = actual["joint"]
    np.testing.assert_allclose(target*1000,log["conservative_target_mm"],atol=1e-12,rtol=0)
    np.testing.assert_allclose((bary*prior[rows]).sum(axis=1)*1000,log["original_marker_lift_mm"],atol=1e-10,rtol=0)
    assert abs(prior.sum()*1000-log["original_total_mm"])<1e-10

    # This native pose has an identity transform and motion exactly on Z.
    # All non-marker vertices are fixed to this rounded prior by the complete 027 stroke.
    after = (grid["local"][:,2].astype(float)+prior/metres).astype(np.float32)
    moving = (after!=grid["local"][:,2]) & ~np.isin(np.arange(len(after)),vertices)
    factor = Fraction(float(metres))*1000
    outside = sum(abs(Fraction(float(z))-Fraction(float(old)))*factor for z,old in
                  zip(after[moving],grid["local"][moving,2],strict=True))
    minima = []
    for weights, goal in zip(bary,log["conservative_target_mm"],strict=True):
        need = Fraction(float(goal))-Fraction(float(reserve+1e-9))
        spent = Fraction(0)
        # With fixed total motion, the largest barycentric coefficient gives the greatest progress per mm.
        for weight in sorted((Fraction(float(w)) for w in weights),reverse=True):
            used=min(Fraction(float(caps)),need/weight)
            spent+=used
            need-=used*weight
            if need==0:
                break
        assert need==0
        minima.append(spent)
    lower = outside+sum(minima)
    cap = Fraction(light["total_displacement_cap_mm"])
    assert lower > cap
    return {"scope":"028 full light goal with the existing off-marker brush held fixed",
            "rounded_unmarked_total_mm":float(outside),"min_marked_mm_per_triangle":list(map(float,minima)),
            "full_lower_bound_mm":float(lower),"light_total_cap_mm":float(cap),"minimum_shortfall_mm":float(lower-cap)}


def halfway(case, body, folder, actual_full_estimate):
    """Use the measured source, light constraints and a fixed half step. Keep the actual target intervals intact."""
    from human_eye_plugin.local_refine_sparse_profile import propose
    public=read(RAW/"intake"/(case+".json"))
    reg=read(checked(public["registration"]))
    grid=arrays(INPUT_MESHES[case])
    assert set(grid)=={"matrix","local","triangles","loops","polygons","world","weights","edges","edge_lengths_m"}
    # Only the damaged input mesh is used. No normal mesh, target truth, moderate stroke or saved displacement is read here.
    evidence=body["target_evidence"]
    assert evidence["geometry_sha256"]==public["base_geometry_sha256"]
    live=read(folder/"MEASURE_1.json")["body"]["target_evidence"]
    assert all(a["interval_mm"]==b["interval_mm"] and a["barycentric"]==b["barycentric"] and
               a["vertices"]==b["vertices"] for a,b in zip(evidence["points"],live["points"],strict=True))
    guide,=[g for g in read(checked(public["sparse_targets"]))["guides"] if g["target_id"]=="guide"]
    axis=np.asarray(reg["view_direction_outward"],float)
    axis/=np.linalg.norm(axis)
    metres=reg["units_m"]
    ids,matrix,limits=mark_equations(guide,evidence,grid,axis,metres*1000)
    status=body["strength_feasibility"]
    light,=status["options"]
    cert=status["dose_lower_bound"]
    y=[Fraction(n,d) for n,d in cert["nonnegative_marker_multipliers"]]
    assert min(y)>=0 and all(sum(w*Fraction(float(v)) for w,v in zip(y,col))<=1 for col in matrix.T)
    bound=sum(w*(Fraction(t)-Fraction(cert["native_marker_slack_mm"])) for w,t in zip(y,cert["conservative_target_mm"]))
    assert float(bound)>=cert["required_native_total_at_least_mm"] and (float(bound)>light["total_displacement_cap_mm"])==(case=="holdout")
    module = ast.parse((RAW/"candidate/src/human_eye_plugin/local_refine_native.py").read_bytes())
    constants = {n.targets[0].id:n.value.value for n in module.body if isinstance(n,ast.Assign)
                 and isinstance(n.targets[0],ast.Name) and isinstance(n.value,ast.Constant)}
    reserve, slope = constants["POSITION_TOLERANCE_M"]*1000, constants["MAX_SLOPE"]
    cap=light["peak_displacement_cap_mm"]
    assert cap==0.68 and reserve==0.002 and slope==0.55
    full=np.maximum(0,limits[:,0]-reserve)
    intermediate=deepcopy(evidence)
    for i,point in enumerate(intermediate["points"]):
        # Adapt only the temporary solver objective. This expression yields exactly half the conservative displacement.
        point["interval_mm"]=[reserve+0.5*full[i],point["interval_mm"][1]]
    direction,fit=propose(intermediate,grid["world"],axis,grid["weights"],grid["edges"],grid["edge_lengths_m"],
                          metres,cap/1000,slope,reserve/1000)
    assert direction is not None and fit["status"]=="proposed"
    transform=grid["matrix"]
    def native(delta):
        local=(grid["local"] + delta@np.linalg.inv(transform[:3,:3]).T).astype(np.float32)
        return local,(local.astype(float)@transform[:3,:3].T+transform[:3,3]-grid["world"])*metres*1000
    coords,delta=native(direction)
    move=np.linalg.norm(delta,axis=1)
    axial=matrix@(delta[ids]@axis)
    lower=limits[:,0]-axial
    remaining=limits-axial[:,None]
    np.testing.assert_allclose(axial,full/2,rtol=0,atol=reserve)
    hard=np.unique(np.concatenate(list(reg["hard_regions"].values())))
    for mask in (hard,grid["weights"]==0):
        assert coords[mask].tobytes()==grid["local"][mask].tobytes()
    start,end=grid["edges"].T
    gradient=float(np.max(np.linalg.norm(delta[start]-delta[end],axis=1)/np.maximum(grid["edge_lengths_m"]*1000,1e-9)))
    assert gradient<=slope and 0<move.max()<=cap and move.sum()<=light["total_displacement_cap_mm"]
    assert np.all(lower>0) and np.array_equal(evidence["points"][0]["interval_mm"],live["points"][0]["interval_mm"])
    # Compare ordinary fixed brush at the same pre-rounding aggregate dose, not at the full light limit.
    fixed=grid["weights"][:,None]*axis*np.linalg.norm(direction,axis=1).sum()/grid["weights"].sum()
    fixed_local,fd=native(fixed)
    fixed_moves=matrix@(fd[ids]@axis)
    assert fixed_local.shape==coords.shape
    px=[np.asarray(p["views"]["target_angle"]["rate_px_per_mm"])*value for p,value in zip(evidence["points"],axial,strict=True)]
    certificate = (face_full_certificate(grid,evidence["points"],axis,metres,light,reserve,slope,actual_full_estimate)
                   if case=="new_config" else None)
    return {"fraction_of_conservative_displacement":0.5,"light_full_status":light["status"],
            "full_native_total_lower_bound_mm":float(bound),"original_intervals_mm":limits.tolist(),
            "disjoint_faces_with_unchanged_brush_certificate":certificate,
            "conservative_full_step_mm":full.tolist(),"partial_native_marker_motion_mm":axial.tolist(),
            "remaining_original_intervals_mm":remaining.tolist(),"expected_oblique_pixel_motion":np.array(px).tolist(),
            "peak_mm":float(move.max()),"total_mm":float(move.sum()),"total_cap_mm":light["total_displacement_cap_mm"],
            "max_edge_gradient":gradient,"out_of_brush_or_hard_coordinate_changes":0,
            "same_pre_rounding_dose_fixed_native_marker_motion_mm":fixed_moves.tolist(),
            "same_pre_rounding_dose_fixed_native_total_mm":float(np.linalg.norm(fd,axis=1).sum()),
            "ordinary_blender_preview_of_half_step":False,"half_step_contacts_or_appearance_tested":False}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    inventory=verify_sources()
    sys.path.insert(0,str(RAW/"candidate/src"))
    model,measures,refusals=model_slots()
    engineering,paths=verify_engineering()
    result={"delivery":DELIVERY,"inventory":inventory,"engineering":engineering,"model":model,
            "light_halfway_offline":{c:halfway(c,b,paths[c],refusals[c]) for c,b in measures.items()}}
    data=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+"\n"
    if args.out:
        args.out.write_bytes(data.encode("utf8"))
    else:
        print(data,end="")


if __name__=="__main__":
    main()
