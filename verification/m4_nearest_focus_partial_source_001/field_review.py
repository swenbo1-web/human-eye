"""Read a closed formal slot, its real MCP bytes, source meshes, pixel maps and returned PNG."""
import argparse
import base64
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import sys
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
from subpatch_diagnostics import PRIOR,read,write,local_polygon,boundary,coords,pixels
sys.path.insert(0,str(PRIOR))
from live_recheck import read_pair,verify_capture,verify_sample,sha,proof
proof.ROOT=ROOT
PRIMARY=("r17","r20","r18","r19")

def geometry():
    fixture=ROOT/"preflight/fixture"
    real={o["name"]:o for o in read(fixture/"CURRENT_SOURCE.json")["objects"]}
    truth=read(fixture/"TRUTH.json")["cases"]
    index=read(PRIOR/"holdout_inputs/INDEX.json")
    geometry=proof.native_geometry()
    for call,g in geometry.items():
        key=call.split("_")[0]
        if key not in PRIMARY:continue
        input_file=fixture/"sealed_holdout"/(key+".json")
        assert input_file.read_bytes()==(PRIOR/"holdout_inputs"/(key+".json")).read_bytes()
        assert sha(input_file)==index[key]["sha256"]
        data=read(input_file);record=truth[key];cap=data["capture"]
        shift=np.asarray(record["translation_m"],dtype=float)
        for raw,role in zip(cap["meshes"],("target","reference","housing")):
            current=real[record[role]]
            points=np.asarray(raw["vertices"],np.float32).astype(float)
            assert raw["faces"]==current["evaluated"]["triangles"]
            assert np.array_equal(points,current["evaluated"]["vertices_local_m"])
            assert np.array_equal(points+shift,current["evaluated"]["vertices_world"])
        shell=cap["meshes"][2];edges=proof.topology(shell)
        local=(np.asarray(shell["vertices"])-data["origin"])@np.asarray(data["rotation"])
        world=real[record["housing"]]["evaluated"]["vertices_world"]
        for rim in data["sections"]:
            ids=[int(np.flatnonzero(np.all(local==q,axis=1)).item()) for q in rim["local_ring_xyz"]]
            assert all(tuple(sorted(edge)) in edges for edge in proof.cyclic(ids))
            points=[proof.vec(world[i]) for i in ids]
            g["sections"].append({"source_ids":ids,"points":points,"faces":proof.ears(points,g["axis"])})
        assert len(g["sections"])==index[key]["section_count"]
        g.update(source=data,shift=shift)
    return geometry

def inspect_slot(arm):
    w=ROOT/"slots"/arm; fixture=ROOT/"preflight/fixture"
    init,last=[read(w/(k+"_capture.json")) for k in ("initial","post")]
    source=read(fixture/"CURRENT_SOURCE.json")
    for c in (init,last):verify_capture(c,source)
    assert init["meshes"]==last["meshes"] and init["display_snapshot"]==last["display_snapshot"]
    end=read(w/"RESULT.json")
    assert end["passed"] and end["worker_exit"]==end["closed"]["blender_exit"]==end["model_consumers"]==0
    assert sha(fixture/"main.blend")==sha(w/"input.blend")==end["closed"]["fixture_sha256_after"]
    queries={v["label"]:v["arguments"] for v in read(fixture/"REQUESTS.json")}
    geom=geometry();out={};wire_count=0
    for ln in (w/"wire/INDEX.jsonl").read_bytes().splitlines():
        import json
        rec=json.loads(ln);tx,rx=read_pair(w,rec);wire_count+=1
        label=rec["label"]
        if label not in queries:continue
        assert tx["params"]["name"]=="human_eye_scene_observe" and tx["params"]["arguments"]==queries[label]
        folder=w/"cases"/label;pr,frames,work=[read(folder/(k+".json")) for k in ("PRODUCER","FRAMES","WORK")]
        blocks=rx["result"]["content"]
        public=json.loads(blocks[0]["text"])
        focus=public["facts"]["focus"]
        assert focus==pr["facts"]["focus"]
        g=geom[label];key=label.split("_")[0]
        pair=proof.prove_witness(g,focus)
        obj_ids={m["name"]:m["object_id"] for m in init["meshes"]}
        for side,who in (("a",g["target"]),("b",g["reference"])):
            assert focus["nearest_surface"]["witness"][side]["host_id"]==obj_ids[who]
        report=[]
        for fr in frames:
            frame=fr["frame"];sample=fr["sample"]
            check=verify_sample(w,init,g["target"],frame,sample)
            if key in PRIMARY:
                t,rims=coords(g["source"],g["shift"])
                mask=pixels(frame,t,rims,g["target"])
                assert mask["predicted_only"]==mask["observed_only"]==0 and mask["observed"]==check["selected_pixels"]
                check["mask"]=mask
                check["outline"]=boundary(frame,init,g["target"])
            report.append(check)
        assert len(report)==len(work["raster_calls"])==pr["work"]["raster_attempts"]<=2
        assert all(t["completed"] for t in work["raster_calls"])
        rel=None;crossings=[];visible_share=None
        images=[base64.b64decode(b["data"],validate=True) for b in blocks if b["type"]=="image"]
        assert len(images)==len(pr["frames"])==int(queries[label]["include_image"])
        if images:
            fr,=pr["frames"]
            assert images[0]==Path(fr["image_path"]).read_bytes()
            rel=verify_sample(w,init,g["target"],fr,focus["sample"])
            if key in PRIMARY and rel["selected_pixels"]>=16:
                crossings=proof.pixel_crossings(g,fr,rel["public_pixel"])
                assert len(crossings)==len(g["sections"])
                rot=np.asarray(g["source"]["rotation"],dtype=int)
                direction=[sum(F(int(rot[j,i]))*F(x) for j,x in enumerate(fr["pose"]["target_to_eye_unit"])) for i in range(3)]
                assert direction[2]>0
                area,_=local_polygon(g["source"],[c/direction[2] for c in direction[:2]])
                assert 0<area<1
                visible_share=str(area)
        stage=pr["stages"].get("focus_view_direction_selection",{})
        result=dict(status=public["status"],gap_m=focus["nearest_surface"]["distance_m"],pair=pair,
            chosen=stage.get("chosen_candidate"),frames=report,published=rel,ray_hits=crossings,
            visible_source_fraction=visible_share,select_ms=stage.get("elapsed_ns",0)/1e6,
            probe_views=pr["work"].get("focus_view_probe_views",0),probe_samples=pr["work"].get("focus_view_probe_samples",0),
            service_ms=(work["service_returned_ns"]-work["service_started_ns"])/1e6,RTT_ms=(rec["received_ns"]-rec["sent_ns"])/1e6,
            actual_response_bytes=rec["rx"]["bytes"])
        assert label not in out
        out[label]=result
    assert set(out)==set(queries)
    assert out["r17_WARM"]["published"]==out["r17"]["published"]
    assert all(not out[k]["frames"] and out[k]["probe_samples"]==0 for k in ("r17_WARM","r17_NO_IMAGE"))
    assert out["r17_NO_IMAGE"]["published"] is None and len(out["VISIBLE"]["frames"])==1
    assert out["VISIBLE"]["published"]["selected_pixels"]>=16
    for k in ("r18","r19","SEALED"):
        assert out[k]["status"]=="unknown" and out[k]["published"]["selected_pixels"]==0
    result={"wire_count":wire_count,"business":len(out),"rasters":sum(len(r["frames"]) for r in out.values()),"cases":out}
    output=HERE/(arm+"_LIVE.json")
    if output.exists():assert read(output)==result
    else:write(output,result)
    print(arm,[(k,r["status"],[v["selected_pixels"] for v in r["frames"]]) for k,r in out.items()])

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("arm",choices=("geometry","A","B"));a=p.parse_args()
    if a.arm=="geometry":print([(k,len(v["sections"])) for k,v in geometry().items()])
    else:inspect_slot(a.arm)
