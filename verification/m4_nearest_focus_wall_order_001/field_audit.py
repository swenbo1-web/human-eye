"""Read the two live sessions' sealed calls, physical frames and source-array measurements."""
import base64
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from field_geometry import native_geometry, prove_witness, pixel_crossings, read
from check_arm import verify_capture
from frame_pixels import sha, verify_frame

def emit(path, value):
    with path.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(value,f,ensure_ascii=False,allow_nan=False,indent=2)
        f.write("\n")

def verify_sample(slot,scene,target,frame,sample):
    anchor = sample.get("sampled_pixel")
    rc = [anchor["row"],anchor["column"]] if anchor else None
    detail = verify_frame(slot,scene,frame,target,0,rc)
    assert detail["selected_pixels"] == sample["selected_surface_pixels"] == sample["primary_surface_pixels"]
    assert frame["frame_identity"] == sample["frame_identity"]
    return detail

def read_pair(slot, exchange):
    packets = []
    for kind in ("tx","rx"):
        pin = exchange[kind]
        path = Path(pin["path"]).resolve(strict=True)
        assert path.is_relative_to(slot) and path.stat().st_size == pin["bytes"] and sha(path)==pin["sha256"]
        packets.append(read(path))
    assert packets[0]["id"] == packets[1]["id"] == exchange["id"] and exchange["success"]
    return packets

def verify_arm(arm):
    slot = ROOT/"slots"/arm
    fixture = ROOT/"preflight/fixture"
    native = read(fixture/"CURRENT_SOURCE.json")
    first,last = (read(slot/f"{key}_capture.json") for key in ("initial","post"))
    for capture in (first,last):
        verify_capture(capture,native)
    assert first["meshes"] == last["meshes"] and first["display_snapshot"] == last["display_snapshot"]
    close = read(slot/"RESULT.json")
    assert close["passed"] and close["worker_exit"] == close["closed"]["blender_exit"] == close["model_consumers"] == 0
    assert sha(fixture/"main.blend") == close["closed"]["fixture_sha256_after"] == sha(slot/"input.blend")
    source = native_geometry()
    req = {q["label"]:q["arguments"] for q in read(fixture/"REQUESTS.json")}
    names = {v["name"]:v for v in first["meshes"]}
    rows = {}
    for line in (slot/"wire/INDEX.jsonl").read_bytes().splitlines():
        exchange = json.loads(line)
        tx,rx = read_pair(slot,exchange)
        label = exchange["label"]
        if label not in req:
            continue
        assert label not in rows and tx["params"]["name"] == "human_eye_scene_observe" and tx["params"]["arguments"]==req[label]
        case = slot/"cases"/label
        prod,frames,work = (read(case/f"{key}.json") for key in ("PRODUCER","FRAMES","WORK"))
        blocks = rx["result"]["content"]
        response = json.loads(blocks[0]["text"])
        focus = response["facts"]["focus"]
        g = source[label]
        assert focus == prod["facts"]["focus"]
        points = prove_witness(g,focus)
        witness = focus["nearest_surface"]["witness"]
        for endpoint,obj in (("a",g["target"]),("b",g["reference"])):
            assert witness[endpoint]["host_id"]==names[obj]["object_id"]
        verified = []
        for f in frames:
            image = verify_sample(slot,first,g["target"],f["frame"],f["sample"])
            image["since_service_start_ms"] = (f["completed_ns"]-work["service_started_ns"])/1e6
            verified.append(image)
        assert len(verified) == len(work["raster_calls"]) == prod["work"]["raster_attempts"] <= 2
        assert all(r["completed"] for r in work["raster_calls"])
        images = [base64.b64decode(b["data"],validate=True) for b in blocks if b["type"]=="image"]
        assert len(images) == len(prod["frames"]) == int(req[label]["include_image"])
        public = None
        sight = []
        if images:
            frame, = prod["frames"]
            assert images[0] == Path(frame["image_path"]).read_bytes()
            public = verify_sample(slot,first,g["target"],frame,focus["sample"])
            sight = pixel_crossings(g,frame,public["public_pixel"])
        select = prod["stages"].get("focus_view_direction_selection",{})
        c = select.get("channel_throat",{})
        name = select.get("chosen_candidate")
        if name and verified:
            np.testing.assert_allclose(select["directions_world"][name],verified[-1]["target_to_eye"],atol=1.e-8,rtol=0)
        gain = next((i+1 for i,f in enumerate(verified) if f["selected_pixels"]>=16),None)
        rows[label] = {"status":response["status"],"target":g["target"],"reference":g["reference"],"target_to_reference_world":g["unit"],
                       "pair_m":points,"gap_m":0.25,"published":public,"frames":verified,
                       "first_eligible":gain,"first_eligible_after_service_start_ms":verified[gain-1]["since_service_start_ms"] if gain else None,
                       "source_rim_crossings":sight,"unobstructed_calibration_rays":g.get("calibrated_clear"),
                       "negative_middle_polygon":g.get("blocked"),"selected_direction":name,
                       "sparse_views":prod["work"].get("focus_view_probe_views",0),"sparse_samples":prod["work"].get("focus_view_probe_samples",0),
                       "selection_ms":select.get("elapsed_ns",0)/1e6,"channel":c,"votes":select.get("votes",{}),
                       "service_ms":(work["service_returned_ns"]-work["service_started_ns"])/1e6,
                       "rtt_ms":(exchange["received_ns"]-exchange["sent_ns"])/1e6}
    assert set(rows)==set(req)
    cold,warm,no = (rows[k] for k in ("s3","s3_WARM","s3_NO_IMAGE"))
    assert not warm["frames"] and not no["frames"] and no["published"] is None
    assert warm["sparse_samples"] == no["sparse_samples"] == warm["sparse_views"] == no["sparse_views"] == 0
    assert warm["published"] == cold["published"]
    return rows

if __name__=="__main__":
    arm,=sys.argv[1:]
    assert arm in ("A","B")
    rows=verify_arm(arm)
    print([(k,[f["selected_pixels"] for f in v["frames"]],v["selected_direction"]) for k,v in rows.items()])
    emit(HERE/f"{arm}_RAW_CHECK.json",rows)
