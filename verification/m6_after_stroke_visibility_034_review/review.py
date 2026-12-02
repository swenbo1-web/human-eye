"""Recompute the rollback and the published state directly from the ordinary 034 runs."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_refine_keep_center_030_review"))
from check import blob_id, checked, git, hash_file, jsonl, read, trees

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-AFTER-STROKE-VISIBILITY-034")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
PUBLIC = "verification/m6_plugin_refine_after_stroke_visibility_034"
DELIVERY = "3d875ca9d9770b0235b04b23403e62dedebc9de3"
BASE = "d0264ece53e8674c2b4f94e6be1d482bc2860cd5"
PATCH = "777585174c472f96b1c3aa6bce36dd1b7433e851"
ARMS = ("stock_002", "candidate_001")
CASES = ("open", "fixed_on_trial_ray", "fixed_beyond_both_rays")


def inventory():
    evidence = read(REPO / PUBLIC / "EVIDENCE.json")
    index = checked(evidence["inventory"])
    assert hash_file(index) == "c7026ddf1a31316d80c48d0ae3063e83f3d73c3bba36426739624bfd5fae80d2"
    manifest = read(index)
    paths = {e["relative"]: checked(e) for e in manifest["files"]}
    assert len(paths) == manifest["entries"] == len(manifest["files"])
    assert all(v == (ROOT/k).resolve() and v.is_relative_to(ROOT) for k,v in paths.items())
    assert sum(v.stat().st_size for v in paths.values()) == manifest["file_bytes"]
    assert all(checked(v) == paths[k] for k,v in evidence["primary_evidence"].items())
    tree = trees(REPO, DELIVERY)
    assert all(blob_id(checked(v).read_bytes()) == tree[PUBLIC+"/"+v["relative"]] for v in evidence["source_files"])
    assert git(REPO,"rev-parse",DELIVERY+"^").decode().strip() == PATCH
    assert git(REPO,"rev-parse",PATCH+"^").decode().strip() == evidence["parent"]
    assert git(REPO,"diff","--name-only",evidence["parent"],PATCH).decode().splitlines() == ["human_eye_plugin/local_refine_native.py"]
    sources = {}
    for name, rev in (("stock",BASE),("candidate",PATCH)):
        pin = read(ROOT/name/"PRODUCT.json")
        assert pin["commit"] == rev
        tree = trees(REPO,rev)
        entries = pin["product"]["identity"]["source_files"]
        with tarfile.open(checked(pin["archive"])) as arm:
            for item in entries:
                k = item["path"]
                data = arm.extractfile(k).read()
                assert data == (ROOT/name/"src"/k).read_bytes()
                assert blob_id(data) == tree[k] and sha256(data).hexdigest() == item["sha256"]
        sources[name] = {"revision":rev,"checked_source_files":len(entries)}
    return dict(entries=len(paths), bytes=manifest["file_bytes"], inventory_sha256=hash_file(index), sources=sources)


def snapshot(slot,name):
    with np.load(slot/(name+"_ARRAYS.npz"),allow_pickle=False) as z:
        return dict(z)


def identical(a,b):
    assert a.keys() == b.keys()
    assert all(x.dtype == b[k].dtype and x.shape == b[k].shape and x.tobytes() == b[k].tobytes() for k,x in a.items())


def wire(slot,channel="ordinary"):
    sent = {x["id"]:x["params"] for x in jsonl(slot/channel/"TX.jsonl") if x.get("method") == "tools/call"}
    replies = {x["id"]:x["result"]["content"] for x in jsonl(slot/channel/"RX.jsonl") if x["id"] in sent}
    assert sent.keys() == replies.keys()
    return [(sent[i], json.loads(parts[0]["text"]), parts[1:]) for i,parts in replies.items()]


def packet(slot,log,name):
    raw = read(slot/(name+".json"))
    assert any(q == {"name":raw["request"]["tool"],"arguments":raw["request"]["arguments"]} and raw["result"] == a
               for q,a,_ in log)
    return raw["result"]


def checked_slot(arm,family,case):
    slot = ROOT/"engineering"/arm/(family+"_"+case)
    client = read(slot/"ordinary/CLOSED.json")
    host = read(slot/"RESULT.json")["gui_close"]
    assert client["exit_code"] == host["exit_code"] == 0 and client["reader_closed"] and host["released_port"]
    assert not client["forced"] and not host["forced"] and host["source_unchanged"]
    log = wire(slot)
    before = snapshot(slot,"SELECTED_MEDIUM")
    trial = snapshot(slot,"TRANSIENT_TRIAL")
    cfg = read(slot/"LIVE_CENTER_TRANSITION_032.json")["local_refine"]
    reg, permit = cfg["registration"], cfg["center_permission"]
    move = np.linalg.norm(trial["world"]-before["world"],axis=1)*reg["units_m"]*1000
    changed = set(map(int,np.flatnonzero(move)))
    assert changed <= set(permit["vertices"]) and all(changed.isdisjoint(h) for h in reg["hard_regions"].values())
    stable = before.keys() - {"evaluated","world","key","key_coordinates"}
    identical({k:before[k] for k in stable},{k:trial[k] for k in stable})
    medium = packet(slot,log,"SELECTED_MEDIUM")
    preview = packet(slot,log,"ACTUAL_TRANSITION_PREVIEW")
    vertices = np.array(reg["source_vertices"])
    axis = np.array(reg["view_direction_outward"])
    reference = cfg["measurement"]["reference"]
    assert hash_file(Path(reference["path"])) == reference["sha256"]
    true_ref = read(Path(reference["path"]))
    target = np.asarray(true_ref["positions_world"])[vertices]
    centers = [float(np.asarray(reg["barycentric"]) @ (target-state["world"][vertices]) @ axis * reg["units_m"]*1000)
               for state in (before,trial)]
    vertex = 7310 if family == "face" else 19021
    monitor = read(slot/"NATIVE_WRITE_MONITOR.json")
    native_receipt = read(slot/"MONITOR_FINISH.json")["response"]["result"]["result"]
    assert native_receipt.startswith("MONITOR_034=") and json.loads(native_receipt.split("=",1)[1]) == monitor
    assert monitor["observer_removed"]
    monitor_events = monitor["events"]
    assert all(e["in_product_write"] for e in monitor_events)
    outcome = dict(changed_points=len(changed),target_vertex=vertex,target_stroke_mm=float(move[vertex]),
                   before_and_tentative_center_mm=centers, geometric_trial=sha256(trial["world"].tobytes()).hexdigest())
    if case == "fixed_on_trial_ray":
        assert [e["tag"] for e in monitor_events] == ["TRANSIENT_TRIAL","CALLBACK_RESTORED"]
        assert monitor_events[0]["at_ns"] < monitor_events[1]["at_ns"]
        assert (monitor["before_attempts"], monitor["after_attempts"]) == (1,2)
        assert monitor["before_ref"] == monitor["after_ref"] == medium["preview_ref"]
        for key in ("CALLBACK_RESTORED","RETURNED_NATIVE"):
            identical(before,snapshot(slot,key))
        identical(snapshot(slot,"ORIGINAL_NATIVE"),snapshot(slot,"REVERTED_ORIGINAL"))
        hits = [read(slot/("ACTUAL_"+k+"_RAY_DECODED.json")) for k in
                ("SELECTED_MEDIUM","TRANSIENT_TRIAL","CALLBACK_RESTORED","RETURNED_MEDIUM")]
        assert all(row["center"]["owner"] == reg["object_name"] for row in hits)
        assert [row["target"]["owner"] for row in hits] == [reg["object_name"],trial["foreground_name"].item(),reg["object_name"],reg["object_name"]]
        assert 3.9 < hits[1]["target"]["front_gap_mm"] < 4.1
        assert hits[1] == monitor_events[0]["rays"] and hits[2] == monitor_events[1]["rays"]
        assert preview["status"] == "no_repair" and preview["selected_draft_restored_exactly"]
        assert preview["reason"] == "local_refine_transition_actual_write_visibility_unverified"
        hist = preview.get("rejected_trial",preview)
        assert preview["preview_ref"] == medium["preview_ref"] != preview["rejected_trial_ref"]
        if arm == "candidate_001":
            assert preview["transition"]["status"] == "unchanged" and preview["transition"]["writable_vertices"] == []
            assert hist["is_current"] is False and hist["transiently_written"] is True
            assert hist["preview_ref"] == preview["rejected_trial_ref"] and hist["disposition"] == "rejected_and_rolled_back"
            assert preview["transition"]["evaluated_geometry_sha256"] == medium["evaluated_geometry_sha256"] != hist["evaluated_geometry_sha256"]
            assert abs(hist["transient_readback"]["center_actual_mm"]-centers[1]) < 1e-6
        else:
            assert preview["transition"]["writable_vertices"] and preview["transition"]["status"] == "proposed"
            assert abs(preview["transition"]["center"]["actual_mm"]-centers[1]) < 1e-6
        unknown = [v["source_vertex"] for v in hist["visibility_after"]["unknown_vertices"]]
        assert vertex in unknown and vertex not in [v["source_vertex"] for v in hist["visibility_before"]["unknown_vertices"]]
        retained = packet(slot,log,"MEASURE_RETAINED_MEDIUM")
        assert abs(retained["target_depth_mm"]-centers[0]) < 1e-6 and retained["writes"] == 0
        assert packet(slot,log,"READ_RETAINED_MEDIUM")["preview_ref"] == medium["preview_ref"]
        for name in ("REJECTED_REVIEW","REJECTED_VIEW","REJECTED_COMMIT"):
            assert "expired" in packet(slot, log, name)["error"]
        assert packet(slot,log,"REJECTED_RESULT")["saved"] is False
        assert packet(slot,log,"MEASURE_AFTER_ATTEMPT")["transition"]["reason"] == "local_refine_trial_attempt_limit_reached"
        assert not list((slot/"delivery").glob("*.blend"))
        outcome.update(returned_center_mm=retained["target_depth_mm"], foreground_gap_mm=hits[1]["target"]["front_gap_mm"],
                       writable_displayed_in_current=len(preview["transition"]["writable_vertices"]),saved_files=0)
    else:
        assert [e["tag"] for e in monitor_events] == ["TRANSIENT_TRIAL"]
        identical(trial,snapshot(slot,"ACTUAL_TRIAL"))
        assert preview["status"] == "previewed" and preview["transition_detection"]["read_only"]
        cd = preview["transition_detection"]["center"]
        assert np.allclose(centers,[cd["before_target_depth_mm"],cd["target_depth_mm"]],atol=1e-6,rtol=0)
        outcome["saved_files"] = len(list((slot/"delivery").glob("*.blend")))
        if case == "open":
            saved = packet(slot,wire(slot,"independent_product_reopen"),"PRODUCT_VERIFY_REOPEN")
            p = saved["verification"]["process"]
            assert saved["verified"] and p["exit_code"] == 0 and p["process_reaped"] and not p["forced"]
            assert p["pid"] != host["pid"] and outcome["saved_files"] == 1
        else:
            assert outcome["saved_files"] == 0
    return outcome


def regressions():
    base = ROOT/"engineering/regressions_001"
    results = {}
    for fam, i in (("face",7310),("richie",19021)):
        slot = base/(fam+"_point_only")
        calls = wire(slot)
        response = packet(slot,calls,"ACTUAL_TRANSITION_PREVIEW")
        review = packet(slot,calls,"READ_DETECTION_POINTS" if fam == "face" else "READ_RETAINED_MEDIUM")
        row, = [r for r in review["transition_detection"]["points"] if r["source_vertex"] == i]
        assert row["classification"] == "unknown" and row["signed_residual_mm"] is None
        assert row["new_displacement_mm"] == 0 and not row["within_authorized_write_support"]
        if fam == "face":
            old,new = (snapshot(slot,name)["evaluated"] for name in ("SELECTED_MEDIUM","ACTUAL_TRIAL"))
            assert np.sum(np.any(old != new,axis=1)) == 67 and old[i].tobytes() == new[i].tobytes()
        else:
            assert response["status"] == "no_repair"
        results[slot.name] = {"target":i,"classification":row["classification"],"target_mm":0}
    for case,op,code in (("face_external","commit","external_edit"),("face_wrong_layer","bind","registered_shape_key")):
        slot = base/case
        actual, = [ans["error"] for ask,ans,_ in wire(slot) if ask["arguments"].get("op") == op and code in ans.get("error","")]
        assert not list((slot/"delivery").glob("*.blend"))
        results[case] = actual
    return results


def main():
    result = {"archive":inventory(),"cases":{}}
    for family in ("face","richie"):
        runs = {arm: {case:checked_slot(arm,family,case) for case in CASES} for arm in ARMS}
        digests = {r["geometric_trial"] for arm in runs.values() for r in arm.values()}
        assert len(digests) == 1
        result["cases"][family] = runs
    result["candidate_formal_model_runs"] = 0
    result["ordinary_regressions"] = regressions()
    (HERE/"RESULTS.json").write_bytes((json.dumps(result,indent=2)+"\n").encode())


if __name__ == "__main__":
    main()
