"""Recover the formal scene, original MCP bytes, frame matrices, source geometry and closed-process receipts."""
import base64
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from blind_foreground import ROOT,OLD,read,write,source
from audit_foreground import check_ray_geometry
from live_verification import proof,read_pair,verify_capture,sha
from pixel_review import check_artifact
from probe_review import geometry
proof.ROOT=ROOT

def native_scene():
    folder=ROOT/"preflight/fixture";objects={o["name"]:o for o in read(folder/"CURRENT_SOURCE.json")["objects"]}
    truth=read(folder/"TRUTH.json")["cases"];orig=OLD/"threshold/holdout_inputs"
    fixed=read(orig/"INDEX.json")
    scenes=proof.native_geometry()
    for label,scene in scenes.items():
        k=label.split("_")[0]
        if k not in fixed:continue
        receipt=truth[k];file=folder/"sealed_holdout"/(k+".json")
        assert file.read_bytes()==(orig/file.name).read_bytes() and sha(file)==fixed[k]["sha256"]
        data=read(file);shift=np.asarray(receipt["translation_m"])
        roles={"Piece":"target","Reference":"reference","Shell":"housing","Panel":"screen"}
        for raw in data["capture"]["meshes"]:
            live=objects[receipt[roles[raw["name"]]]]
            coords=np.asarray(raw["vertices"],dtype=np.float32).astype(float)
            assert live["native"]==live["evaluated"]
            evaluated=live["evaluated"]
            assert np.array_equal(evaluated["vertices_local_m"],coords) and np.array_equal(evaluated["vertices_world"],coords+shift)
            assert evaluated["triangles"]==raw["faces"]
        shell=data["capture"]["meshes"][2];edges=proof.topology(shell)
        xyz=np.asarray(objects[receipt["housing"]]["evaluated"]["vertices_world"])
        local=(np.asarray(shell["vertices"])-data["origin"])@np.asarray(data["rotation"])
        for spec in data["sections"]:
            ids=[int(np.flatnonzero(np.all(local==p,axis=1)).item()) for p in spec["local_ring_xyz"]]
            assert all(tuple(sorted(e)) in edges for e in proof.cyclic(ids))
            points=[proof.vec(xyz[i]) for i in ids]
            scene["sections"].append(dict(source_ids=ids,points=points,faces=proof.ears(points,scene["axis"])))
        scene.update(data=data,shift=shift)
    return scenes

def review(arm):
    slot=ROOT/"slots"/arm;f=ROOT/"preflight/fixture"
    capture,last=[read(slot/(s+"_capture.json")) for s in ("initial","post")]
    for c in (capture,last):verify_capture(c,read(f/"CURRENT_SOURCE.json"))
    assert capture["meshes"]==last["meshes"] and capture["display_snapshot"]==last["display_snapshot"]
    finish=read(slot/"RESULT.json")
    assert finish["closed"]["blender_exit"]==finish["worker_exit"]==finish["model_consumers"]==0
    assert sha(f/"main.blend")==finish["closed"]["fixture_sha256_after"]==sha(slot/"input.blend")
    requests={q["label"]:q["arguments"] for q in read(f/"REQUESTS.json")}
    geometry_map=native_scene()
    out={};calls=0;tools=None
    if arm=="B":
        from feedback_proof import verify_feedback
    else:verify_feedback=None
    for source_line in (slot/"wire/INDEX.jsonl").read_bytes().splitlines():
        rec=json.loads(source_line);tx,rx=read_pair(slot,rec);name=rec["label"];calls+=1
        if tx.get("method")=="tools/list":tools=rx["result"]["tools"]
        if name not in requests:continue
        assert tx["params"]["name"]=="human_eye_scene_observe" and tx["params"]["arguments"]==requests[name]
        path=slot/"cases"/name;pr,work,frames=[read(path/(s+".json")) for s in ("PRODUCER","WORK","FRAMES")]
        text,*blocks=rx["result"]["content"];body=json.loads(text["text"]);pub=body["facts"]["focus"]
        assert pub==pr["facts"]["focus"] and not rx["result"].get("isError")
        for key in ("stages","generation_stages"):
            shown=(body.get(key,{}).get("focus_view_direction_selection",{}).get("rectangular_channel") or {})
            assert "localized_probe" not in shown
        scene=geometry_map[name];who=scene["target"];pair=proof.prove_witness(scene,pub)
        hosts={m["name"]:m["object_id"] for m in capture["meshes"]}
        for side,role in (("a","target"),("b","reference")):
            assert pub["nearest_surface"]["witness"][side]["host_id"]==hosts[scene[role]]
        constructed=[]
        for fr in frames:
            px=fr["sample"].get("sampled_pixel")
            checked=check_artifact(slot,capture,fr["frame"],who,0,[px["row"],px["column"]] if px else None)
            assert fr["sample"]["selected_surface_pixels"]==checked["selected_pixels"]
            constructed.append(checked)
        assert len(constructed)==pr["work"]["raster_completed"]==pr["work"]["raster_attempts"]==len(work["raster_calls"])<=2
        assert all(c["completed"] for c in work["raster_calls"])
        assert len(blocks)==int(requests[name]["include_image"])==len(pr["frames"])
        image=None;crossings=[]
        if blocks:
            fr,=pr["frames"];block,=blocks
            assert block["type"]=="image" and base64.b64decode(block["data"],validate=True)==Path(fr["image_path"]).read_bytes()
            pix=pub["sample"].get("sampled_pixel");rc=[pix["row"],pix["column"]] if pix else None
            image=check_artifact(slot,capture,fr,who,0,rc)
            assert image["selected_pixels"]==pub["sample"]["selected_surface_pixels"]
            assert (body["status"]=="complete")==(image["selected_pixels"]>=16)
            if body["status"]=="complete":
                crossings=proof.pixel_crossings(scene,fr,rc)
                assert len(crossings)==len(scene["sections"])
        st=pr["stages"].get("focus_view_direction_selection",{})
        if "data" in scene:
            _,tri,rims=geometry(scene["data"],capture,who,0,scene["shift"])
            probes=check_ray_geometry(pr,capture,who,0,tri,rims,verify_feedback)
        else:
            assert not (st.get("rectangular_channel") or {}).get("localized_probe")
            probes=dict(used=False,uniform=len(st.get("votes",{}))*64,extra=0)
        out[name]=dict(status=body["status"],pair=pair,constructed=constructed,image=image,rim_crossings=len(crossings),
                      probes=probes,work=pr["work"],rtt_ms=(rec["received_ns"]-rec["sent_ns"])/1e6,
                      service_ms=(work["service_returned_ns"]-work["service_started_ns"])/1e6,
                      public_bytes=len(text["text"].encode()),wire_rx_bytes=rec["rx"]["bytes"],
                      stages_ms={k:v["elapsed_ns"]/1e6 for k,v in pr["stages"].items() if isinstance(v,dict) and "elapsed_ns" in v},
                      raster_kernel_ms=[(v["closed_ns"]-v["started_ns"])/1e6 for v in work["raster_calls"]])
    assert set(out)==set(requests) and tools
    assert out["s82_WARM"]["image"]==out["s82"]["image"] and not out["s82_WARM"]["constructed"]
    assert out["s82_NO_IMAGE"]["image"] is None and not out["s82_NO_IMAGE"]["constructed"]
    assert all(not out[k]["probes"]["extra"] for k in ("s82_WARM","s82_NO_IMAGE","VISIBLE"))
    assert out["SEALED"]["status"]=="unknown"
    result=dict(correctly_closed=True,official_slot_passed=finish["passed"],slot_ms=finish["complete_slot_ns"]/1e6,
                business=len(out),exchanges=calls,tools=[t["name"] for t in tools],cases=out,
                rasters=sum(len(v["constructed"]) for v in out.values()))
    write(HERE/(arm+"_LIVE.json"),result)
    print(arm,[(k,[f["selected_pixels"] for f in v["constructed"]],v["probes"]["extra"]) for k,v in out.items()])

if __name__=="__main__":
    if sys.argv[1]=="geometry":print([(k,len(v["sections"])) for k,v in native_scene().items()])
    else:review(sys.argv[1])
