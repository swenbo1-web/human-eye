"""Cross-check each formal view layer, held process and public image against its own current world-space mesh."""
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from independent_inputs import ROOT,read,write
from independent_review import check
from review_geometry import nearest,witness
from live_verification import proof,read_pair,sha,verify_capture

FIXTURE=ROOT/"preflight/fixture"
CASES=("a12","face_limit","owner_limit","THRESHOLD","VISIBLE","SEALED")

def scope(label):return "a12" if label in ("a12_WARM","a12_NO_IMAGE") else label
def active_capture(slot,label):return read(slot/"scenarios"/scope(label)/"before.json")

def current_scene(v,orig,cap):
    target,reference=v["target"],v["reference"]
    objects={m["name"]:m for m in orig["objects"]}
    verify_capture(cap,orig)
    assert orig["view_layer"]==cap["display_snapshot"]["view_layer"]["name"] and cap["unit"]=="m" and orig["scale_length"]==1
    keys={r["host_id"]:r for r in cap["display_snapshot"]["objects"]}
    for m in cap["meshes"]:
        o=objects[m["name"]];snapshot=keys[m["object_id"]]
        assert o["native"]==o["evaluated"] and snapshot["visible_get"]==o["visible"]
        assert snapshot["instance_id"]==cap["host_identity"]["object_instances"][m["object_id"]]
    tris={n:proof.mesh_triangles(o) for n,o in objects.items()}
    target_tri=tris[target][0];axis,=[i for i in range(3) if len({p[i] for p in target_tri})==1]
    obstacles=[(name,i,t) for name,ts in tris.items() if objects[name]["visible"] for i,t in enumerate(ts) if (name,i)!=(target,0)]
    scene=dict(target=target,reference=reference,axis=axis,triangles=tris,obstacles=obstacles,sections=[])
    if "sealed_source_local_copy" not in v:
        return scene,dict(sections=[],origin=[0,0,0],rotation=np.eye(3).tolist())
    local=Path(v["sealed_source_local_copy"]["path"]);prev=Path(v["sealed_source"]["path"])
    assert sha(local)==v["sealed_source_local_copy"]["sha256"] and local.read_bytes()==prev.read_bytes()
    data=read(local);shift=np.array(v["translation_m"])
    for obj in v["ordered_source_objects"]:
        info=v["foreground_storage"][obj];before=data["capture"]["meshes"][info["historical_ordinal"]]
        ev=objects[obj]["evaluated"];verts=np.asarray(before["vertices"],dtype=np.float32).astype(float)
        assert np.array_equal(ev["vertices_local_m"],verts) and np.array_equal(ev["vertices_world"],verts+shift)
        assert before["faces"]==ev["triangles"]
    shell=data["capture"]["meshes"][2];world=objects[v["housing"]]["evaluated"]["vertices_world"]
    loc=(np.array(shell["vertices"])-data["origin"])@np.array(data["rotation"])
    edges=proof.topology(shell)
    for sec in data["sections"]:
        ids=[int(np.flatnonzero(np.all(loc==p,axis=1)).item()) for p in sec["local_ring_xyz"]]
        assert all(tuple(sorted(edge)) in edges for edge in proof.cyclic(ids))
        points=[proof.vec(world[i]) for i in ids]
        scene["sections"].append(dict(source_ids=ids,points=points,faces=proof.ears(points,axis)))
    return scene,data

def run(arm):
    slot=ROOT/"slots"/arm;scope_native=read(FIXTURE/"CURRENT_SOURCE.json")["scenarios"];truth=read(FIXTURE/"TRUTH.json")["cases"]
    formal=read(slot/"RESULT.json");end=read(slot/"closed.json")
    assert formal["worker_exit"]==end["blender_exit"]==formal["model_consumers"]==0
    assert end["fixture_sha256_before"]==end["fixture_sha256_after"]==sha(FIXTURE/"main.blend")==sha(slot/"input.blend") and end["same_before_after_capture"]
    brackets=read(slot/"SCOPES.json");assert brackets["restore_same_geometry_identities_display"]
    assert [v["scenario"] for v in brackets["scenarios"]]==list(CASES)
    current={};captured={};distances={};switch_ms={}
    for key in CASES:
        loc=slot/"scenarios"/key;cap=active_capture(slot,key);after=read(loc/"after.json")
        assert {k:v for k,v in cap.items() if k not in ("capture_state","revision")}=={k:v for k,v in after.items() if k not in ("capture_state","revision")}
        assert read(loc/"BRACKET.json")["same_geometry_identities_display"] and cap["source"]=="blender"
        if key!="a12":
            switch=read(loc/"SWITCH.json");raw=switch["held_native_receipt"];assert raw["native_pid"]==end["pid"] and raw["scenario"]==key
            switch_ms[key]=(switch["received_ns"]-switch["sent_ns"])/1e6
        current[key]=current_scene(truth[key],scope_native[key],cap);captured[key]=cap
        distances[key]=nearest(cap,truth[key]["target"],truth[key]["reference"])
    before=read(slot/"initial_capture.json");post=read(slot/"post_capture.json")
    assert before==captured["a12"] and post["meshes"]==before["meshes"] and post["display_snapshot"]==before["display_snapshot"]
    expected={q["label"]:q["arguments"] for q in read(FIXTURE/"REQUESTS.json")}
    result={};tools=None;exchanges=0
    for line in (slot/"wire/INDEX.jsonl").read_bytes().splitlines():
        meta=json.loads(line);tx,rx=read_pair(slot,meta);exchanges+=1;label=meta["label"]
        if tx["method"]=="tools/list":tools=rx["result"]["tools"]
        if label not in expected:continue
        key=scope(label);cap=captured[key];scene,data=current[key];who=scene["target"];ref=scene["reference"]
        assert tx["params"]["name"]=="human_eye_scene_observe" and tx["params"]["arguments"]==expected[label]
        block,*images=rx["result"]["content"];body=json.loads(block["text"])
        assert all(json.dumps(k) not in block["text"] for k in ("localized_probe","seed_samples","excluded_spans")) and not rx["result"].get("isError")
        folder=slot/"cases"/label;prod=read(folder/"PRODUCER.json");frames=read(folder/"FRAMES.json");work=read(folder/"WORK.json")
        assert len(frames)==len(work["raster_calls"])==prod["work"]["raster_completed"]==prod["work"]["raster_attempts"]<=2
        assert all(r["completed"] for r in work["raster_calls"])
        assert len(images)==int(expected[label]["include_image"])==len(prod["frames"])
        if images:
            record=check(slot,cap,prod,body,images[0],who,ref,data,offset=truth[key].get("translation_m",(0,0,0)),known=distances[key],batches=arm=="B")
            if record["sample_rc"] and scene["sections"]:
                verify=proof.pixel_crossings(scene,prod["frames"][0],record["sample_rc"])
                assert len(verify)==len(scene["sections"])
                record["housing_rims_crossed"]=len(verify)
            if label.endswith("_WARM"):
                assert not frames and prod["work"]["result_cache_hit"] and record["optic"]==result["a12"]["optic"]
        else:
            assert not frames and not prod["frames"] and not prod["work"].get("focus_localized_probe_samples")
            record=dict(status=body["status"],witness=witness(body["facts"]["focus"],cap,(who,ref),distances[key]),
                        frames=[],rays=dict(extra=0,uniform=0),materialized=0,emitted_images=0)
        record.update(rtt_ms=(meta["received_ns"]-meta["sent_ns"])/1.e6,service_ms=(work["service_returned_ns"]-work["service_started_ns"])/1.e6,
                      service_stages_ms={k:v["elapsed_ns"]/1e6 for k,v in prod["stages"].items() if isinstance(v,dict) and "elapsed_ns" in v},
                      actual_render_kernel_ms=[(s["closed_ns"]-s["started_ns"])/1e6 for s in work["raster_calls"]])
        result[label]=record
    assert list(result)==list(expected) and len(tools)==5
    assert result["THRESHOLD"]["status"]==result["SEALED"]["status"]=="unknown" and result["VISIBLE"]["complete"]
    out=dict(formal_slot_pass=bool(formal["passed"]),slot_ms=formal["complete_slot_ns"]/1.e6,exchanges=exchanges,model=0,
             tools=[t["name"] for t in tools],switch_ms=switch_ms,cases=result,owned_Blender=1,business=len(result),
             actual_rasters=sum(s["materialized"] for s in result.values()))
    write(HERE/(arm+"_LIVE_CHECK.json"),out)
    print(arm,[(k,v["status"],v.get("optic",{}).get("selected"),v["rays"]["extra"]) for k,v in result.items()])

if __name__=="__main__":run(sys.argv[1])
