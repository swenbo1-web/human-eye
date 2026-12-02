"""Independently audit 032 from archived work, ordinary wire replies and real model image inputs."""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_refine_keep_center_030_review"))
from check import app_events, blob_id, checked, git, hash_file, jsonl, production, read, relax, trees

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
DIR = "verification/m6_plugin_refine_center_transition_032"
HEAD = "3643bc199d58d80a03ead0fd67eda35814adb422"
HASH = "75bd43cd5d8b3f1a0604b885c6b9ff56a4aac7e91be5d9e16503227533c0ead5"


def inventory():
    ev = read(REPO / DIR / "EVIDENCE.json")
    assert ev["contract"].startswith("d185ba3028577e978b946f500b514c2918669ec2:")
    index = checked(ev["inventory"])
    assert index == ROOT / "RAW_INVENTORY.json" and hash_file(index) == HASH
    manifest = read(index)
    files = {v["relative"]: checked(v) for v in manifest["files"]}
    assert len(files) == len(manifest["files"]) == manifest["entries"]
    assert sum(v.stat().st_size for v in files.values()) == manifest["file_bytes"]
    assert all(v.is_relative_to(ROOT) and v == (ROOT / k).resolve() for k, v in files.items())
    assert all(checked(v) == files[k] for k,v in ev["primary_evidence"].items())
    tree = trees(REPO, HEAD)
    for row in ev["source_files"]:
        assert blob_id(checked(row).read_bytes()) == tree[DIR + "/" + row["relative"]]
    sources = {}
    for arm in ("original", "candidate", "candidate_loaded"):
        pin = read(ROOT / arm / "PRODUCT.json")
        rev = pin["commit"]
        ident = pin["product"]["identity"]
        tree = trees(REPO, rev)
        with tarfile.open(checked(pin["archive"])) as tar:
            for ent in ident["source_files"]:
                k = ent["path"]
                body = tar.extractfile(k).read()
                assert blob_id(body) == tree[k] and sha256(body).hexdigest() == ent["sha256"]
                assert body == (ROOT / arm / "src" / k).read_bytes()
        sources[arm] = [rev, ident["source_sha256"], len(ident["source_files"])]
    chain = [HEAD, sources["candidate_loaded"][0], sources["candidate"][0], ev["parent"], sources["original"][0]]
    assert all(git(REPO, "rev-parse", c+"^").decode().strip() == p for c,p in zip(chain,chain[1:]))
    return dict(raw_count=len(files), bytes=manifest["file_bytes"], inventory=HASH, sources=sources)


def arrays(pin):
    with np.load(checked(pin), allow_pickle=False) as f:
        return dict(f)


def directions(points, tri):
    t = points[tri]
    n = np.cross(t[:,1] - t[:,0], t[:,2] - t[:,0])
    size = np.linalg.norm(n, axis=1)
    assert (size > 0).all()
    return n / size[:, None], size


def ordinary(slot):
    asks = {v["id"]:v for v in jsonl(slot / "ordinary/TX.jsonl") if v.get("method") == "tools/call"}
    out = {}
    for packet in jsonl(slot / "ordinary/RX.jsonl"):
        idx = packet["id"]
        if idx not in asks:
            continue
        items = packet["result"]["content"]
        out[idx] = (asks[idx]["params"]["arguments"].get("op"), json.loads(items[0]["text"]), len(items)-1)
    assert len(out) == len(asks)
    return out


def asset(family):
    slot = ROOT / "engineering/candidate_002" / family
    cfg = read(slot / "LIVE_CENTER_TRANSITION_032.json")["local_refine"]
    reg, permit = cfg["registration"], cfg["center_permission"]
    inputs = read(ROOT / "intake" / (family+".json"))
    quality = read(ROOT / "scoring" / (family+"_quality") / "QUALITY.json")
    start, source = (arrays(inputs[k]["arrays"]) for k in ("medium_native", "original_native"))
    saved = arrays(quality["cold_native"]["final"]["artifact"])
    center = arrays(quality["cold_native"]["center_only_reopened"]["artifact"])
    matched = arrays(quality["control_arrays"]["same_dose_uniform"])
    ref_pin = cfg["measurement"]["reference"]
    assert hash_file(Path(ref_pin["path"])) == ref_pin["sha256"]
    reference = np.array(read(Path(ref_pin["path"]))["positions_world"])
    tri = source["triangles"]
    frozen = read(slot / "ACTUAL_TRANSITION_PREVIEW.json")["result"]
    wire = ordinary(slot)
    preview_id, = [i for i,(op,value,_) in wire.items() if op=="preview_transition" and value==frozen]
    assert wire[preview_id][2]==0 and not any(n for i,(_,_,n) in wire.items() if i<=preview_id)
    summary = frozen["transition_detection"]
    assert summary["writes"]==0 and not summary["work"]["forecast_used"] and not summary["images"]
    assert summary["binding"]["approved_reference_sha256"]==ref_pin["sha256"]
    details = read(slot/"READ_DETECTION_POINTS.json")["result"]
    assert any(value == details for _,value,_ in wire.values())
    rows = details["transition_detection"]["points"]
    assert set(r["source_vertex"] for r in rows)==set(permit["inspection_vertices"])
    ids = np.array(permit["inspection_vertices"])
    selected_tri = tri[reg["source_triangle"]]
    assert selected_tri.tolist()==reg["source_vertices"]
    bary = np.array(reg["barycentric"])
    axis = np.array(reg["view_direction_outward"])/np.linalg.norm(reg["view_direction_outward"])
    mm = reg["units_m"]*1000
    incident_edges = np.unique(np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    transition = np.isin(np.arange(len(reference)),reg["transition_vertices"])
    hard = np.isin(np.arange(len(reference)), list(set().union(*reg["hard_regions"].values())))
    inside = transition[incident_edges].all(axis=1)
    lengths = np.linalg.norm(source["world"][incident_edges[:,0]]-source["world"][incident_edges[:,1]],axis=1)*mm
    d=np.full(len(reference),np.inf)
    d[selected_tri]=np.linalg.norm(source["world"][selected_tri]-bary@source["world"][selected_tri],axis=1)*mm
    d=relax(d,incident_edges[inside],lengths[inside])
    support=np.isin(np.arange(len(reference)),ids)&transition&~hard&(d<reg["max_radius_m"]*1000)
    support[np.unique(incident_edges[transition[incident_edges[:,0]]!=transition[incident_edges[:,1]]])]=False
    faces = tri[support[tri].all(axis=1)]
    ref_normal, area = directions(reference,faces)
    metrics={}
    for name,data in (("start",start),("saved",saved),("center_only",center),("matched_dose",matched)):
        assert all(data[k].tobytes()==source[k].tobytes() for k in ("triangles","matrix"))
        delta=(reference-data["world"])*mm
        axial=delta@axis
        normal,_=directions(data["world"],faces)
        angle=np.degrees(np.arccos(np.clip((ref_normal*normal).sum(axis=1),-1,1)))
        metrics[name]=dict(center_mm=float(bary@axial[selected_tri]),rms_mm=float(np.sqrt((delta[ids]**2).sum(axis=1).mean())),
            over=int((axial[ids]>.105).sum()), mean_normal_deg=float(np.average(angle,weights=area)),
            total_motion_mm=float((np.linalg.norm(data["world"]-start["world"],axis=1)*mm).sum()))
    assert abs(metrics["saved"]["center_mm"]-.5*metrics["start"]["center_mm"])<=.02
    assert abs(metrics["saved"]["center_mm"]-metrics["center_only"]["center_mm"])<1e-8
    assert abs(metrics["saved"]["total_motion_mm"]-metrics["matched_dose"]["total_motion_mm"])<.001
    if family=="face":
        assert metrics["center_only"]["rms_mm"]-metrics["saved"]["rms_mm"]>=.06
        assert metrics["center_only"]["mean_normal_deg"]-metrics["saved"]["mean_normal_deg"]>=2
    else:
        assert saved["local"].tobytes()==center["local"].tobytes()==matched["local"].tobytes()
    distance_a=(reference-start["world"])@axis*mm
    distance_b=(reference-saved["world"])@axis*mm
    motion=np.linalg.norm(saved["world"]-start["world"],axis=1)*mm
    moved=np.flatnonzero((saved["local"]!=start["local"]).any(axis=1))
    assert set(moved)<=set(frozen["transition"]["writable_vertices"]) and not hard[moved].any()
    assert not (distance_b[ids]<-.105).any()
    for r in rows:
        v=r["source_vertex"]
        witness=r["source_face_witness"]
        assert v in witness["source_vertices"] and tri[witness["source_triangle"]].tolist()==witness["source_vertices"]
        assert abs(r["signed_residual_mm"]-distance_b[v])<1e-7 and abs(r["before_signed_residual_mm"]-distance_a[v])<1e-7
        assert abs(r["new_displacement_mm"]-motion[v])<1e-7
        vclass="remaining_dent" if distance_b[v]>.105 else "within_tolerance" if abs(distance_b[v])<=.095 else "borderline"
        assert vclass == r["classification"]
    outside={"face":7030,"richie":19405}[family]
    assert outside not in ids and outside not in moved and distance_b[outside]==distance_a[outside]>.105
    native=read(HERE/(family+"_readback.json"))
    assert native["states"]=={k:sha256(d["local"].tobytes()).hexdigest() for k,d in
                              (("source",source),("accepted",start),("preview",saved))}
    fixed=native["fixed_position_directions"]
    report=summary["fixed_position_normals"]
    assert fixed["corner_count"]==report["fixed_vertex_evaluated_corners_with_changed_normals"]
    assert abs(fixed["max_corner_deg"]-report["maximum_fixed_position_corner_normal_change_deg"])<1e-8
    assert abs(fixed["max_adjacent_face_deg"]-report["maximum_adjacent_face_normal_change_deg"])<1e-8
    physical=read(slot/"SAME_DRAFT_AFTER_PHOTOS.json")["result"]["checks"]
    for field in ("contact_and_face_orientation_relative_to_selected","contact_and_face_orientation"):
        v=physical[field]
        assert v["status"]=="pass" and v["scope"]["endpoint_only"]
        assert v["contacts"]["unknown_pair_count"]==v["contacts"]["new_penetration_count"]==0
        assert v["flips"]["fail_count"]==v["flips"]["unknown_count"]==0
    cold=read(ROOT/"scoring"/(family+"_candidate_visual")/"RESULT.json")
    assert all(p["reaped"] and p["exit_code"]==0 for p in cold["processes"].values())
    pictures={}
    for role,pin in cold["published_vs_reopened"].items():
        pub,repeat=checked(pin["published_png"]),checked(pin["reopened_png"])
        assert pub.read_bytes()==repeat.read_bytes()
        pictures[role]=hash_file(pub)
    case,narrow,point,broad=native["findings"]
    assert case["original_registration"]=="surface_visible"
    assert narrow["original_registration"]!="surface_visible" and narrow["stock_report_center"]=="qualified_measurement"
    assert point["original_registration"]=="surface_visible" and point["accepted_center_hit"]["owner"]=="Subject"
    assert all(r["preview_first_hit"]["owner"]=="Temporary visibility control" for r in (narrow,point,broad))
    assert point["point_classification"]=="remaining_dent" and point["forecast_target_movement_mm"]>0
    assert broad["point_classification"]=="unknown" and broad["forecast_target_movement_mm"] in (None,0)
    return dict(metrics=metrics,points=len(rows),moved=int(len(moved)),native_vertices=len(start["local"]),
                whole_normals_denominator=len(faces),fixed_normal_changes=fixed,strict_residuals=summary["residual_counts"],
                outside_control=[outside,float(distance_b[outside])], actual_detector_seconds=summary["work"]["actual_read_wall_ns"]/1e9,
                delivered=checked(cold["delivery"]).as_posix(),pngs=pictures)


def controls():
    base=ROOT/"engineering/candidate_002"
    bad=read(base/"face_external/STAGE.json")
    a,b=(arrays(bad[k]) for k in ("actual_native_before","actual_native_after"))
    changes={k:np.flatnonzero(np.any(a[k]!=b[k],axis=1)).tolist() for k in ("evaluated","key","source")}
    assert changes=={"evaluated":[7030],"key":[7030],"source":[]}
    response=read(base/"face_external/UNPERMITTED_EXTERNAL_SAVE.json")
    assert response["isError"] and "external" in response["result"]["error"] and not list((base/"face_external/delivery").glob("*.blend"))
    occluded=read(base/"face_occluded/OCCLUSION_DETECTOR_RESULT.json")
    assert occluded["source_vertex"]==8061 and occluded["classification"]=="unknown"
    assert not occluded["within_authorized_write_support"] and occluded["signed_residual_mm"] is None
    strict=read(base/"face/STRICT_READ.json")["result"]["transition"]
    w=strict["inner_limiting_witness"]
    assert w["native_path_vertices"]==[8356,8509] and w["requested_additional_axial_mm"]>w["geometric_additional_axial_upper_mm"]
    assert read(base/"face/STRICT_WRITE_ATTEMPT.json")["result"]["wrote_shape_key"] is False
    return dict(external_native_changes=changes, external_save_error=response["result"]["error"], original_wide_occluded=8061,
        strict_inner_points=strict["region_counts"]["inner_points"], strict_counterexample=w)


def model(role, pictures):
    slot=ROOT/"runtime"/(role+"_001")/"face"
    turn=read(slot/"turn_1/TURN.json")
    rows, sent, _=production(slot)
    calls, seen, usage=app_events(slot,turn["turn_id"])
    assert [(r["name"],r["args"]) for r in rows]==calls and [i for _,i in seen]==sent
    first=next(r for r in rows if "transition_detection" in r["body"])
    det=first["body"]["transition_detection"]
    req={k:next(at for at,(digest,_) in seen if digest==v) for k,v in pictures.items()}
    def seconds(ns): return (ns-turn["posted_ns"])/1e9
    before=read(slot/"START_NATIVE.json")["response"]["result"]["result"]
    after=read(slot/"NATIVE_AFTER.json")["response"]["result"]["result"]
    assert json.loads(before.split("=",1)[1])==json.loads(after.split("=",1)[1])
    assert not list((slot/"delivery").glob("*.blend")) and all(r["args"].get("op")!="commit" for r in rows)
    if role=="editor":
        assert first["args"]["op"]=="preview_transition" and first["back"]<min(req.values())
        reverted,=[r for r in rows if r["args"].get("op")=="revert"]
        assert reverted["body"]["selected_draft_restored_exactly"] and reverted["sent"]>max(req.values())
        assert reverted["body"]["evaluated_geometry_sha256"]==det["binding"]["selected_geometry_sha256"]
        decision="reverted_to_accepted_medium"
    else:
        assert det["binding"]["historical_trial"] and det["coordinate_checks"]["status"]=="unknown"
        assert all(r["args"].get("op") in ("review","measure","view_preview") for r in rows)
        decision="suggested_keep_historical_trial_read_only"
    receipt=read(slot/"RESULT.json")
    assert receipt["gui_close"]["exit_code"]==receipt["app_close"]["exit_code"]==0
    assert receipt["gui_close"]["process_reaped"] and receipt["app_close"]["readers_joined"]
    assert turn["final"] and (slot/"turn_1/FINAL.txt").is_file()
    return dict(calls=len(calls),received_images=len(seen),same_required_images=len(req),
                detector_seconds=seconds(first["back"]),complete_images_seconds=seconds(max(req.values())),
                final_seconds=seconds(turn["final_ns"]),selected_geometry=det["binding"]["selected_geometry_sha256"],
                trial_geometry=det["binding"]["evaluated_geometry_sha256"],
                reference=det["binding"]["approved_reference_sha256"],decision=decision,files_selected=0,usage=usage)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--reopen",action="store_true",help="Repeat the private Blender endpoint and visibility controls")
    opts=parser.parse_args()
    index=inventory()
    assets={}
    for case in ("face","richie"):
        if opts.reopen:
            pin=read(ROOT/"scoring"/(case+"_candidate_visual")/"RESULT.json")
            cmd=[pin["processes"]["preview"]["argv"][0],"--background","--factory-startup","--disable-autoexec","-t","2",
                 str(checked(pin["delivery"])),"--python-exit-code","43","--python",str(HERE/"reopen.py"),"--",str(ROOT),case]
            proc=subprocess.run(cmd,capture_output=True,timeout=80,check=True)
            result,=[json.loads(l.partition(b"=")[2]) for l in proc.stdout.splitlines() if l.startswith(b"M6_INDEPENDENT=")]
            (HERE/(case+"_readback.json")).write_bytes((json.dumps(result,ensure_ascii=False,indent=2)+"\n").encode())
        assets[case]=asset(case)
    models={k:model(k,assets["face"]["pngs"]) for k in ("editor","reviewer")}
    for k in ("selected_geometry","trial_geometry","reference"):
        assert models["editor"][k]==models["reviewer"][k]
    result=dict(inventory=index,assets=assets,ordinary_controls=controls(),models=models)
    (HERE/"RESULTS.json").write_bytes((json.dumps(result,indent=2,ensure_ascii=False)+"\n").encode())
    print("Source archive, cold mesh states, native witnesses, original ordinary replies and same-trial model delivery verified.")
