"""Planning-side independent read of sealed mesh predictions, first hits and actual model input."""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-HELD-OUT-SKIN-TARGET-075")
WORK = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
SEAL = "c8b98c56830eb575c4f0ea1d9c5488bf71e1dda7"
MANIFEST_SHA = "00e1476fdb192fdb95ccdb83cc46d96413621611e7a01ade949a5725aa3b9cff"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def pinned(info):
    path = Path(info["path"])
    assert sha(path) == info["sha256"] and path.stat().st_size == info["bytes"]
    return path


def files():
    manifest_path = RAW / "RAW_INVENTORY.json"
    assert sha(manifest_path) == MANIFEST_SHA
    manifest = read(manifest_path)
    seen = set()
    for record in manifest["files"]:
        path = pinned(record).resolve()
        assert path == (RAW / record["relative"]).resolve() and path.is_relative_to(RAW.resolve()) and path not in seen
        seen.add(path)
    size = sum(i.stat().st_size for i in seen)
    assert len(seen) == manifest["entries"] == 2033 and size == manifest["file_bytes"]
    index = json.loads(subprocess.check_output(["git", "show", SEAL +
        ":verification/m6_plugin_held_out_skin_target_075/EVIDENCE.json"], cwd=WORK))
    for entry in [*index["source_files"], *index["primary_evidence"].values()]:
        pinned(entry)
    builds = []
    for folder in ("product_001", "product_002"):
        catalogue = read(RAW/folder/"PRODUCT.json")["product"]
        tree = subprocess.check_output(["git","ls-tree","-rz",catalogue["commit"]],cwd=WORK)
        objects = {}
        for raw in tree.rstrip(b"\0").split(b"\0"):
            meta, name = raw.split(b"\t",1)
            objects[name.decode()] = meta.split()[-1].decode()
        for item in catalogue["identity"]["source_files"]:
            content = (RAW/folder/"src"/item["path"]).read_bytes()
            assert hashlib.sha1(b"blob " + str(len(content)).encode() + b"\0" + content).hexdigest() == objects[item["path"]]
            assert hashlib.sha256(content).hexdigest() == item["sha256"]
        builds.append({"commit":catalogue["commit"], "verified_blobs":len(catalogue["identity"]["source_files"])})
    return {"submission":SEAL,"inventory_sha256":MANIFEST_SHA,"verified":len(seen),"bytes":size,"builds":builds}


def forecasts():
    root = RAW / "fixture"
    release = read(root/"runner_input/release_001/RELEASE.json")
    permit = read(root/"scored/scored_001/REVEAL_AUTHORITY.json")
    earlier = read(pinned(release["affected_prediction_pin"]))["rows"]
    assert release["affected_prediction_pin"] == permit["earlier_affected_freeze"]
    all_rows = read(pinned(permit["all_predictions"]))["rows"]
    keys = lambda entries: {(r["subject"], r["case"], r["method"]):r for r in entries}
    early, final = keys(earlier), keys(all_rows)
    assert len(early) == 18 and len(final) == 30 and all(final[k] == v for k,v in early.items())
    results = {}
    for role in ("artec","lee_perry_smith"):
        seal = read(root/"private_score/build_003"/role/"SEAL.json")
        with np.load(pinned(seal["raw_healthy"])) as truth:
            healthy = truth["healthy_depth"]
        role_result = {}
        for case in ("wide","narrow","foreground","healthy","different_light"):
            records = [final[role,case,m] for m in ("ring","bilateral","prior")]
            with np.load(pinned(records[0]["current_data"])) as value:
                valid = value["valid"] & value["target"] & np.isfinite(healthy)
                current, area, faces, uv = (value[k] for k in ("current","areas","source_ids","uv"))
                center, = np.flatnonzero(np.isclose(uv[:,0],0.) & np.isclose(uv[:,1],.1875))
                lines = {k:int(np.unique(faces[valid & value[k]]).size) for k in ("line_h","line_v","line_p")}
            pred = []
            for row in records:
                with np.load(pinned(row["forecast"])) as obj:
                    values = {k:obj[k] for k in ("estimate","lower","upper","action","usable")}
                assert not np.any(values["action"])
                pred.append(values)
            both = valid & pred[1]["usable"] & pred[2]["usable"]
            def rms(estimate):
                return float(np.sqrt(np.average((estimate[both]-healthy[both])**2, weights=area[both]))) if np.any(both) else None
            role_result[case] = {"valid":int(valid.sum()),"distinct_faces":int(np.unique(faces[valid]).size),
                "faces_on_lines":lines,"valid_per_method":[int((valid & m["usable"]).sum()) for m in pred],
                "common_B_C":int(both.sum()),"weighted_rms_keep_mirror_prior_U":[rms(current),rms(pred[1]["estimate"]),rms(pred[2]["estimate"])],
                "center":{}}
            for k,m in zip(("mirror","prior"),pred[1:]):
                if m["usable"][center] and valid[center]:
                    role_result[case]["center"][k] = {"actual_needed_U":float(healthy[center]-current[center]),
                        "suggested_U":float(m["estimate"][center]-current[center]),
                        "lower_to_upper_U":[float(m[n][center]-current[center]) for n in ("lower","upper")]}
            if case in ("healthy","different_light"):
                arrays = [current,valid]+[m[k] for m in pred for k in ("estimate","lower","upper","usable","action")]
                if case == "healthy":
                    clean = arrays
                else:
                    assert all(np.array_equal(a,b,equal_nan=True) for a,b in zip(clean,arrays,strict=True))
        results[role] = role_result
    return {"injury_and_foreground_predictions_frozen":len(early),"total_frozen":len(final),"actions":0,"by_subject":results}


def wind():
    results = {}
    for stage in ("before","052","068"):
        folder = RAW/"wind/reading_001"/stage
        src = read(folder/"READINGS.json")
        rays = read(folder/"actual_rays/RAYS.json")["rows"]
        assert all(r["position_and_polygon_match"] and r["actual_owner"] == r["expected_owner"] and
                   r["actual_polygon"] == r["expected_polygon"] for r in rays)
        line = src["lines"]["registered_horizontal"]
        def sag(side):
            points = line[side]["points"]
            assert all(p["status"]=="measured" for p in points)
            x = np.array([p["front"]["world"][0] for p in points])*1000
            return np.linspace(x[0],x[-1],len(x))-x
        contrast = sag("target") - sag("reference")
        known = sum(p["status"]=="measured" for p in src["lines"]["longitudinal"]["target"]["points"])
        assert int(src["patch"]["bilaterally_read_and_own_endpoints"])==251
        results[stage] = {"center_inter_eye_mm":float(contrast[len(contrast)//2]),"whole_line_inter_eye_rms_mm":float(np.sqrt(np.mean(contrast**2))),
                          "target_center_from_own_chord_mm":float(sag("target")[len(contrast)//2]),"vertical_valid_sites":known,
                          "horizontal_sites":len(contrast),"paired_patch":251,"patch_sites":377,"independent_hits":len(rays)}
    return results


def actual_consumer():
    slot = RAW/"consumer/lee_perry_smith/app_formal_001"
    turn = read(slot/"turn_1/TURN.json")
    assessed = []
    for file in (slot/"service_wire").glob("*/OUT.jsonl"):
        for msg in map(json.loads,file.read_bytes().splitlines()):
            for part in msg.get("result",{}).get("content",[]):
                if part.get("text","").startswith('{"status": "assessed"'):
                    assessed.append(part["text"])
    full, = assessed
    body=json.loads(full)
    assert body["geometry_edit_authorized"] is False
    images = {}
    text = []
    with (slot/"app_protocol/RX.jsonl").open("rb") as events, (slot/"app_protocol/RX_TIMES.jsonl").open("rb") as timestamps:
        for packet,stamp in zip(events,timestamps,strict=True):
            evt=json.loads(packet)
            params=evt.get("params") or {}
            if evt.get("method")!="rawResponseItem/completed" or params.get("turnId")!=turn["turn_id"]:
                continue
            item=params.get("item",{})
            if item.get("type")!="custom_tool_call_output":
                continue
            t=json.loads(stamp)["at_ns"]-turn["posted_ns"]
            for block in item["output"]:
                if block.get("text","").startswith('{"status": "assessed"'):
                    text.append((t,block["text"]))
                elif block["type"]=="input_image":
                    binary=base64.b64decode(block["image_url"].split(",",1)[1],validate=True)
                    with Image.open(io.BytesIO(binary)) as image:
                        image.load()
                        images[hashlib.sha256(binary).hexdigest()]=[list(image.size),t]
    (t,visible),=text
    assert len(full)==50599 and visible[:20000]==full[:20000] and visible[-20000:]==full[-20000:]
    assert all(json.dumps(v,ensure_ascii=False) in visible for v in body["estimators"].values())
    final=(slot/"turn_1/FINAL.txt").read_text(encoding="utf-8-sig")
    links = re.findall(r'\]\(([^)]+)\)',final)
    assert len(links)==2 and len(images)==2
    for link in links:
        path=Path(link.strip("<>"))
        assert images[sha(path)]==[[1440,1440],t]
        with Image.open(path) as image:
            image.load()
    return {"model_turns":1,"full_service_chars":len(full),"retained_source_chars":40000,"omitted":len(full)-40000,
            "images_and_summary_s":t/1e9,"final_s":(turn["final_ns"]-turn["posted_ns"])/1e9,"opened_links":2,
            "distinct_in_model_png":len(images),"direction":"insufficient","identifiable_healthy_target":False}


if __name__ == "__main__":
    report = {"sealed_files":files(),"heldout":forecasts(),"wind":wind(),"consumer":actual_consumer()}
    (HERE/"REVIEW.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
