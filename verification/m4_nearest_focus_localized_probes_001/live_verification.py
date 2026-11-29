"""Check both ends of the formal MCP reads, closed Blender scene, rays, pixel counts and costs."""
import argparse
import base64
from pathlib import Path
import sys
import json
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from probe_review import inspect,geometry
from pixel_review import check_artifact
from holdout_experiment import OLD,read,write
sys.path.insert(0,str(OLD))
from field_review import proof,read_pair,verify_capture,sha
proof.ROOT=ROOT
PINNED={"p33":"holdout_inputs/p33.json","p34":"holdout_inputs/p34.json","p37":"holdout_inputs/p37.json",
        "CENTER_STRIP":"single_ray_controls/visible_narrow_strip/INPUT.json","OPAQUE":"single_ray_controls/visible_screen/INPUT.json"}

def native():
    fixture=ROOT/"preflight/fixture"
    objects={m["name"]:m for m in read(fixture/"CURRENT_SOURCE.json")["objects"]}
    rows=read(fixture/"TRUTH.json")["cases"]
    geo=proof.native_geometry()
    for label,info in geo.items():
        k=label.split("_")[0] if label.startswith("p33_") else label
        if k not in PINNED:continue
        expected=OLD/PINNED[k];actual=fixture/"sealed_holdout"/(k+".json")
        assert expected.read_bytes()==actual.read_bytes()
        data=read(actual);record=rows[k]
        by_name={"Piece":"target","Reference":"reference","Shell":"housing","Screen":"screen"}
        shift=np.array(record["translation_m"])
        for raw in data["capture"]["meshes"]:
            original=objects[record[by_name[raw["name"]]]]
            evaluated=original["evaluated"]
            verts=np.array(raw["vertices"],dtype=np.float32).astype(float)
            assert np.array_equal(evaluated["vertices_local_m"],verts)
            assert np.array_equal(evaluated["vertices_world"],verts+shift)
            assert evaluated["triangles"]==raw["faces"] and original["native"]==evaluated
        shell=data["capture"]["meshes"][2]
        edges=proof.topology(shell);real=objects[record["housing"]]["evaluated"]["vertices_world"]
        local=(np.array(shell["vertices"])-data["origin"])@np.array(data["rotation"])
        for section in data["sections"]:
            ids=[int(np.flatnonzero(np.all(local==p,axis=1)).item()) for p in section["local_ring_xyz"]]
            assert all(tuple(sorted(edge)) in edges for edge in proof.cyclic(ids))
            points=[proof.vec(real[j]) for j in ids]
            info["sections"].append({"source_ids":ids,"points":points,"faces":proof.ears(points,info["axis"])})
        info.update(case_key=k,input=data,translation=shift)
    return geo

def review(arm):
    slot=ROOT/"slots"/arm;f=ROOT/"preflight/fixture"
    first,last=[read(slot/(k+"_capture.json")) for k in ("initial","post")]
    for c in (first,last): verify_capture(c,read(f/"CURRENT_SOURCE.json"))
    assert first["meshes"]==last["meshes"] and first["display_snapshot"]==last["display_snapshot"]
    close=read(slot/"RESULT.json")
    assert close["passed"] and close["worker_exit"]==close["closed"]["blender_exit"]==close["model_consumers"]==0
    assert sha(f/"main.blend")==close["closed"]["fixture_sha256_after"]==sha(slot/"input.blend")
    requests={q["label"]:q["arguments"] for q in read(f/"REQUESTS.json")}
    geo=native();out={};calls=0
    for line in (slot/"wire/INDEX.jsonl").read_bytes().splitlines():
        rec=json.loads(line);tx,rx=read_pair(slot,rec);label=rec["label"];calls+=1
        if label not in requests:continue
        assert tx["params"]["name"]=="human_eye_scene_observe" and tx["params"]["arguments"]==requests[label]
        path=slot/"cases"/label;pr,work,frames=[read(path/(k+".json")) for k in ("PRODUCER","WORK","FRAMES")]
        blocks=rx["result"]["content"];public=json.loads(blocks[0]["text"]);focus=public["facts"]["focus"]
        assert focus==pr["facts"]["focus"]
        scene=geo[label];who=scene["target"];pair=proof.prove_witness(scene,focus)
        ids={m["name"]:m["object_id"] for m in first["meshes"]}
        for key,role in (("a","target"),("b","reference")):
            assert focus["nearest_surface"]["witness"][key]["host_id"]==ids[scene[role]]
        drawings=[]
        for fr in frames:
            p=fr["sample"].get("sampled_pixel")
            artifact=check_artifact(slot,first,fr["frame"],who,0,[p["row"],p["column"]] if p else None)
            assert artifact["selected_pixels"]==fr["sample"]["selected_surface_pixels"]
            drawings.append(artifact)
        assert len(drawings)==len(work["raster_calls"])==pr["work"]["raster_attempts"]<=2 and all(c["completed"] for c in work["raster_calls"])
        imgs=[base64.b64decode(b["data"],validate=True) for b in blocks if b["type"]=="image"]
        assert len(imgs)==int(requests[label]["include_image"])==len(pr["frames"])
        ret=None;crossings=[]
        if imgs:
            frame,=pr["frames"];assert imgs[0]==Path(frame["image_path"]).read_bytes()
            p=focus["sample"].get("sampled_pixel")
            rc=[p["row"],p["column"]] if p else None
            ret=check_artifact(slot,first,frame,who,0,rc)
            assert ret["selected_pixels"]==focus["sample"]["selected_surface_pixels"]
            assert (ret["selected_pixels"]>=16)==(public["status"]=="complete")
            if public["status"]=="complete" and scene["sections"]:
                crossings=proof.pixel_crossings(scene,frame,rc)
                assert len(crossings)==len(scene["sections"])
        stage=pr["stages"].get("focus_view_direction_selection",{})
        if "input" in scene:
            _,tri,rims=geometry(scene["input"],first,who,0,scene["translation"])
            local=inspect(pr,first,who,0,tri,rims)
        else:
            assert not (stage.get("rectangular_channel") or {}).get("localized_probe")
            local={"used":False,"grid_samples":len(stage.get("votes",{}))*64,"localized_samples":0}
        out[label]=dict(status=public["status"],pair=pair,frames=drawings,published=ret,crossings=crossings,
                        probes=local,work=pr["work"],selection_ms=stage.get("elapsed_ns",0)/1.e6,
                        raster_calls_ms=[(v["closed_ns"]-v["started_ns"])/1.e6 for v in work["raster_calls"]],
                        producer_stages_ms={k:v["elapsed_ns"]/1.e6 for k,v in pr["stages"].items() if isinstance(v,dict) and "elapsed_ns" in v},
                        service_ms=(work["service_returned_ns"]-work["service_started_ns"])/1.e6,
                        RTT_ms=(rec["received_ns"]-rec["sent_ns"])/1.e6,rx_bytes=rec["rx"]["bytes"])
    assert set(out)==set(requests)
    assert out["p33_WARM"]["published"]==out["p33"]["published"] and not out["p33_WARM"]["frames"]
    assert out["p33_NO_IMAGE"]["published"] is None and not out["p33_NO_IMAGE"]["frames"]
    assert not any(out[k]["probes"]["localized_samples"] for k in ("p33_WARM","p33_NO_IMAGE","VISIBLE"))
    assert all(out[k]["status"]=="unknown" for k in ("p37","OPAQUE","SEALED"))
    write(HERE/(arm+"_LIVE.json"),dict(exchange_count=calls,business=len(out),rasters=sum(len(v["frames"]) for v in out.values()),cases=out))
    print(arm,[(k,[fr["selected_pixels"] for fr in v["frames"]],v["probes"]["localized_samples"]) for k,v in out.items()])

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("which");args=parser.parse_args()
    if args.which=="geometry":print([(k,len(v["sections"])) for k,v in native().items()])
    else:review(args.which)
