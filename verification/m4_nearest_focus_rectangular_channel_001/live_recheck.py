"""Reconstruct each public Blender response from its closed-slot arrays and the original meshes."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import sys
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
RUNS=ROOT.parent
previous=RUNS/"M4-NEAREST-FOCUS-WALL-ORDER-001/review/admin"
assert sha256((previous/"field_audit.py").read_bytes()).hexdigest()=="df73c91e91e34985c1fb4058f93bb00140a9c1bb3e4acf1cc09c88686ed6c4c4"
sys.path.insert(0,str(previous))
from field_audit import read, read_pair, verify_capture, verify_sample, sha, emit
import native_proof as proof
proof.ROOT=ROOT

def geometry():
    fixture=ROOT/"preflight/fixture"
    obj={v["name"]:v for v in read(fixture/"CURRENT_SOURCE.json")["objects"]}
    all_geometry=proof.native_geometry()
    truth=read(fixture/"TRUTH.json")["cases"]
    prior=RUNS/"M4-NEAREST-FOCUS-STRAIGHT-CREASE-001/review/admin"
    pins={"h13":(prior/"holdout_inputs/h13.json","74c287b24acb91093c49d118739e712af2b6396807c354abec4e1f78e374528f"),
          "v71":(prior/"critical_section/holdout_inputs/v71.json","4ac3eb10d5df33f9b7e7525ae0123ab478e5186ae8a588b114d1bb795d48b68b"),
          "v72":(prior/"critical_section/holdout_inputs/v72.json","127444ca80e088076d24a6a4e487937ac72344addf562da54be984609448c190")}
    for label,g in all_geometry.items():
        name=label.split("_")[0]
        if name not in pins:
            continue
        input_file=fixture/"sealed_holdout"/(name+".json")
        original,pin=pins[name]
        assert sha256(input_file.read_bytes()).hexdigest()==pin and input_file.read_bytes()==original.read_bytes()
        src=read(input_file)
        cap=src["capture"]["meshes"]
        shell=truth[name]["housing"]
        for raw,key in zip(cap,("target","reference","housing")):
            m=obj[truth[name][key]]
            actual=m["evaluated"]
            coords=np.asarray(raw["vertices"],np.float32).astype(float)
            matrix=np.asarray(m["matrix_world"])
            assert np.array_equal(coords,actual["vertices_local_m"])
            assert raw["faces"]==actual["triangles"]
            assert np.array_equal(coords@matrix[:3,:3].T+matrix[:3,3],actual["vertices_world"])
        shell_mesh=obj[shell]["evaluated"]
        local=(np.asarray(cap[2]["vertices"])-src["origin"])@np.asarray(src["rotation"])
        topology=proof.topology(cap[2])
        for section in src["sections"]:
            idx=[]
            for q in section["local_ring_xyz"]:
                j,=np.flatnonzero(np.all(local==q,axis=1))
                idx.append(int(j))
            assert all(tuple(sorted(edge)) in topology for edge in proof.cyclic(idx))
            points=[proof.vec(shell_mesh["vertices_world"][j]) for j in idx]
            g["sections"].append({"source_ids":idx,"points":points,"faces":proof.ears(points,g["axis"])})
        assert len(g["sections"])==15
        g["shell"]=shell
        if src["clear_direction_world"] is None:
            assert name=="v72"
            continue
        direction=proof.vec(src["clear_direction_world"])
        g["unobstructed_grid"]=sum(all(proof.hit(p,direction,tri) is None for _,_,tri in g["obstacles"])
                                     for p in proof.lattice(g["triangles"][g["target"]][0]))
        assert g["unobstructed_grid"]==15
        g["shell"]=shell
    return all_geometry

def slot_record(arm):
    slot=ROOT/"slots"/arm
    fixture=ROOT/"preflight/fixture"
    native=read(fixture/"CURRENT_SOURCE.json")
    first,last=(read(slot/(n+"_capture.json")) for n in ("initial","post"))
    for cap in (first,last):
        verify_capture(cap,native)
    assert first["meshes"]==last["meshes"] and first["display_snapshot"]==last["display_snapshot"]
    close=read(slot/"RESULT.json")
    assert close["passed"] and close["worker_exit"]==close["closed"]["blender_exit"]==close["model_consumers"]==0
    assert sha(fixture/"main.blend")==close["closed"]["fixture_sha256_after"]==sha(slot/"input.blend")
    sources=geometry()
    requests={q["label"]:q["arguments"] for q in read(fixture/"REQUESTS.json")}
    names={m["name"]:m for m in first["meshes"]}
    result={}
    for ln in (slot/"wire/INDEX.jsonl").read_bytes().splitlines():
        exchange=json.loads(ln)
        tx,rx=read_pair(slot,exchange)
        label=exchange["label"]
        if label not in requests:
            continue
        assert label not in result and tx["params"]["name"]=="human_eye_scene_observe" and tx["params"]["arguments"]==requests[label]
        subdir=slot/"cases"/label
        producer,fs,work=(read(subdir/(key+".json")) for key in ("PRODUCER","FRAMES","WORK"))
        blocks=rx["result"]["content"]
        parsed=json.loads(blocks[0]["text"])
        focus=parsed["facts"]["focus"]
        assert focus==producer["facts"]["focus"]
        g=sources[label]
        pair=proof.prove_witness(g,focus)
        for key,who in (("a",g["target"]),("b",g["reference"])):
            assert focus["nearest_surface"]["witness"][key]["host_id"]==names[who]["object_id"]
        checked=[]
        for record in fs:
            view=verify_sample(slot,first,g["target"],record["frame"],record["sample"])
            view["publish_since_service_entry_ms"]=(record["completed_ns"]-work["service_started_ns"])/1e6
            checked.append(view)
        assert len(checked)==len(work["raster_calls"])==producer["work"]["raster_attempts"]<=2
        assert all(k["completed"] for k in work["raster_calls"])
        imgs=[base64.b64decode(b["data"],validate=True) for b in blocks if b["type"]=="image"]
        assert len(imgs)==len(producer["frames"])==int(requests[label]["include_image"])
        published=None
        crosses=[]
        if imgs:
            frame,=producer["frames"]
            assert imgs[0]==Path(frame["image_path"]).read_bytes()
            published=verify_sample(slot,first,g["target"],frame,focus["sample"])
            crosses=proof.pixel_crossings(g,frame,published["public_pixel"])
        selection=producer["stages"].get("focus_view_direction_selection",{})
        name=selection.get("chosen_candidate")
        if name and checked:
            np.testing.assert_allclose(selection["directions_world"][name],checked[-1]["target_to_eye"],atol=1e-8,rtol=0)
        channel=selection.get("channel_throat",{})
        full_work=producer["work"]
        own=[]
        for path in channel.get("paths",[]):
            if first["meshes"][path["object_index"]]["name"]==g.get("shell"):
                own.append(path)
        result[label]={"status":parsed["status"],"gap_m":focus["nearest_surface"]["distance_m"],"pair_m":pair,
            "unit_target_to_ref":g["unit"],"target":g["target"],"published":published,"frames":checked,"scope_crossings":crosses,
            "qualifying_grid":g.get("unobstructed_grid"),"own_channel_paths":own,"channel_totals":{k:v for k,v in channel.items() if isinstance(v,(int,float,bool,str))},
            "selection":name,"sparse_views":full_work.get("focus_view_probe_views",0),"sparse_samples":full_work.get("focus_view_probe_samples",0),
            "select_ms":selection.get("elapsed_ns",0)/1e6,"service_ms":(work["service_returned_ns"]-work["service_started_ns"])/1e6,
            "rtt_ms":(exchange["received_ns"]-exchange["sent_ns"])/1e6}
    assert set(requests)==set(result)
    cold,warm,no=[result[k] for k in ("h13","h13_WARM","h13_NO_IMAGE")]
    assert warm["published"]==cold["published"] and no["published"] is None
    assert not warm["frames"] and not no["frames"] and warm["sparse_samples"]==no["sparse_samples"]==warm["sparse_views"]==no["sparse_views"]==0
    assert not result["SEALED"]["published"]["selected_pixels"] and result["SEALED"]["status"]=="unknown"
    assert len(result["VISIBLE"]["frames"])==1 and result["VISIBLE"]["published"]["selected_pixels"]>=16
    v72=result["v72"]
    assert v72["status"]=="unknown" and max(f["selected_pixels"] for f in v72["frames"])==0
    for case in ("h13","v71","v72"):
        row=result[case]
        if row["published"]["selected_pixels"]>=16:assert len(row["scope_crossings"])==15
    return result

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm",choices=("A","B","geometry"))
    opt=parser.parse_args()
    if opt.arm=="geometry":
        print([(k,g.get("unobstructed_grid"),len(g["sections"])) for k,g in geometry().items()])
    else:
        rows=slot_record(opt.arm)
        emit(HERE/(opt.arm+"_RAW_CHECK.json"),rows)
        print([(k,[f["selected_pixels"] for f in v["frames"]],v["selection"]) for k,v in rows.items()])
