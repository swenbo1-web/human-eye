"""Independently check the files, native surface data, rendered pixels and model receipts from 072."""
import base64
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image


OUT = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072").resolve()
COMMIT = "b1cef7cf813054c09a6bc366a8e40e20156fc27a"
MANIFEST = "f991d63f8384549d69b8c1dea1bedee63005a97dc81530ec4b82bb3cbb29ed07"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rgb(path):
    with Image.open(path) as frame:
        return np.asarray(frame.convert("RGB")).astype(np.int16)


def source():
    path = ROOT / "RAW_INVENTORY.json"
    catalog = read(path)
    assert sha(path) == MANIFEST
    seen = set()
    size = 0
    for row in catalog["files"]:
        item = (ROOT / row["relative"]).resolve()
        assert item.is_relative_to(ROOT) and item == Path(row["path"]).resolve() and item not in seen
        assert item.stat().st_size == row["bytes"] and sha(item) == row["sha256"]
        seen.add(item)
        size += row["bytes"]
    assert len(seen) == catalog["entries"] == 2308 and size == catalog["file_bytes"]
    runtime = read(ROOT / "candidate_002/PRODUCT.json")["product"]
    assert runtime["commit"] == COMMIT
    tree = subprocess.check_output(["git", "ls-tree", "--full-tree", "-rz", COMMIT], cwd=OUT)
    blobs = {p.decode(): meta.split()[-1].decode() for meta,p in
             (line.split(b"\t",1) for line in tree.rstrip(b"\0").split(b"\0"))}
    rows = runtime["identity"]["source_files"]
    for row in rows:
        b = (ROOT / "candidate_002/src" / row["path"]).read_bytes()
        assert hashlib.sha256(b).hexdigest() == row["sha256"]
        assert hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest() == blobs[row["path"]]
    return {"files":len(seen), "bytes":size, "inventory_sha256":MANIFEST, "product":COMMIT,
            "runtime_source_files_checked_against_git":len(rows), "runtime_source_sha256":runtime["identity"]["source_sha256"]}


def wind():
    root = ROOT / "wind/matched_rig_factors_002"
    original = read(root / "current/ACTUAL.json")
    actual = read(ROOT / "ordinary/ordinary_002/wind/AUTO_SEAM.json")["value"]["candidates"][0]
    sites = original["point_records"][:2]
    assert [s["original"]["native_triangle"] for s in sites] == [49917,49915]
    step, layers = {}, []
    for site in sites:
        entry = site["original"]
        p,q = entry["baseline_first"],entry["baseline_second"]
        gap = np.linalg.norm(np.subtract(p["world"], q["world"])) * 1000
        assert p["slot"] == q["slot"] and np.isclose(gap,entry["baseline_gap_mm"],atol=.0001)
        layers.append(float(gap))
    coords = {"front":([916,789],[917,789]), "oblique":([690,787],[691,787])}
    for variant in ("current","local_base_color","light_shift","no_custom_normal","explicit_original","donor_a","donor_b"):
        step[variant] = {}
        for role,((ax,ay),(bx,by)) in coords.items():
            photo = rgb(root / variant / (role+".png"))
            step[variant][role] = round(float((photo[by,bx]-photo[ay,ax]) @ [.2126,.7152,.0722]),5)
    raw = read(ROOT / "wind/matched_rig_evidence_002/WIND_DIAGNOSIS.json")
    for variant,values in step.items():
        for role,value in values.items():
            assert abs(value-raw["score"][variant][role]["fixed_primary_edge_step_luma_dn"]) < .0001
    return {"first_box":actual["image_box"], "first_two_source_triangles":[s["original"]["native_triangle"] for s in sites],
            "second_layer_gap_mm":layers, "image_steps_in_255":step}


def angle(a,b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.einsum("ij,ij->i",a,b)))


def face():
    base = ROOT / "independent"
    raw = np.load(base / "fixture_001/private/damaged.npz")
    healthy = np.load(base / "fixture_001/private/healthy.npz")
    enabled = np.load(base / "reopen_001/enabled.npz")
    disabled = np.load(base / "reopen_001/disabled.npz")
    restored = np.load(base / "reopen_001/restored.npz")
    for key in raw.files:
        assert np.array_equal(raw[key], disabled[key]) and np.array_equal(enabled[key], restored[key])
        if key not in ("normal","encoding"):
            assert np.array_equal(raw[key],enabled[key]) and np.array_equal(raw[key],healthy[key])
    touched = np.any(raw["encoding"] != enabled["encoding"], axis=1)
    assert np.array_equal(touched, np.any(raw["normal"] != enabled["normal"],axis=1))
    assert touched.sum() == 18
    before,after = [angle(a["normal"].astype(float),healthy["normal"].astype(float)) for a in (raw,enabled)]
    indices=np.flatnonzero((before[raw["loops"]] > .1).any(axis=1))
    triangles=raw["points"][raw["triangles"][indices]]
    area = .5e6*np.linalg.norm(np.cross(triangles[:,1]-triangles[:,0],triangles[:,2]-triangles[:,0]),axis=1).sum()
    assert len(indices)==13 and np.isclose(area,5.608764082119818)
    old_native=read(ROOT/"image/face_001/legacy/COMMON_BUDGET_PREDICTIONS.json")["result"]["candidates"]
    first = old_native[0]
    photo_scores={}
    for role in ("front","oblique"):
        mask = np.load(base/"truth_001"/(role+".npz"))
        x0,y0,x1,y1=mask["box"]
        face_ids=mask["pixels"]
        known=face_ids>=0
        assert np.array_equal(np.unique(face_ids[known]),indices)
        original=rgb(base/"fixture_001/private/healthy"/(role+".png"))
        previous=rgb(base/"reopen_001/disabled"/(role+".png"))
        selected=rgb(base/"reopen_001/enabled"/(role+".png"))
        published=base/"ordinary/physical_001/face_independent/selected"
        tag="front" if role=="front" else "target_angle"
        assert np.array_equal(previous,rgb(published/(tag+"_before.png")))
        assert np.array_equal(selected,rgb(published/(tag+"_preview.png")))
        err0=np.max(abs(previous-original),axis=2)[y0:y1,x0:x1]
        err1=np.max(abs(selected-original),axis=2)[y0:y1,x0:x1]
        photo_scores[role]={"affected_visible_pixels":int(known.sum()),"over_two_before":int((known&(err0>2)).sum()),
                            "over_two_after":int((known&(err1>2)).sum()),
                            "in_first_071_candidate":int(np.isin(face_ids,first["patch_faces"]).sum())}
    optical=[len(read(ROOT/f"ordinary/ordinary_002/{case}/AUTO_SEAM.json")["value"]["candidates"])
             for case in ("face","healthy","light")]
    assert optical==[0,0,0]
    return {"tested_layer":"corner normals","first_071_source_triangle":first["source_triangle"],"optical_candidates_damage_healthy_light":optical,
            "changed_corners":int(touched.sum()),"unchanged_corners":int((~touched).sum()),"vertices":len(raw["local"]),
            "geometry_exact":True,"cold_reopen_enabled_disabled_restored_exact":True,"affected_triangles":len(indices),
            "affected_area_mm2":float(area),"maximum_angle_deg_before_after":[float(before.max()),float(after.max())],"pixels":photo_scores,
            "editing_scope_origin":"previous engineering driver loaded private/SITE.json to name the 18 allowed rows; solver used current skin only"}


def model(slot):
    root=ROOT/"consumer/app_formal_001"/slot
    turn=read(root/"turn_1/TURN.json")
    final=(root/"turn_1/FINAL.txt").read_text(encoding="utf8").strip()
    got_final=False
    images,calls=[],[]
    with (root/"app_protocol/RX.jsonl").open(encoding="utf8") as stream:
        for line in stream:
            record=json.loads(line)
            p=record.get("params",{})
            if p.get("turnId")!=turn["turn_id"]:
                continue
            item=p.get("item",{})
            if record.get("method")=="item/completed" and item.get("type")=="mcpToolCall":
                calls.append(item["id"])
            if record.get("method")!="rawResponseItem/completed":
                continue
            if item.get("type")=="message" and item.get("phase")=="final_answer":
                assert "".join(e.get("text","") for e in item["content"]).strip()==final
                got_final=True
            for row in item.get("output",[]) if isinstance(item.get("output"),list) else []:
                if row.get("type")=="input_image":
                    data=base64.b64decode(row["image_url"].split(",",1)[1],validate=True)
                    with Image.open(io.BytesIO(data)) as im: im.load()
                    images.append(hashlib.sha256(data).hexdigest())
    expected=read(ROOT/"consumer/app_formal_001/MODEL_EVIDENCE.json")["slots"][slot]
    assert got_final and images==[row["sha256"] for row in expected["actual_model_input_image_blocks"]]
    assert len(set(calls))==len(calls)
    links=re.findall(r"\]\((D:/[^)]+\.png)\)",final,re.I)
    for link in links:
        path=Path(link).resolve()
        assert path.is_relative_to((root/"delivery").resolve()) and sha(path) in images
        with Image.open(path) as im: im.load()
    assert len(links)==2
    return {"actual_tool_calls":len(calls),"actual_images":len(images),"decoded_final_links":len(links),
            "terminal_s":(turn["final_ns"]-turn["posted_ns"])/1e9}


def current_only_corner_selection():
    sealed=read(OUT/"CORNERS.json")
    hidden=set(read(ROOT/"independent/fixture_001/private/SITE.json")["loops"])
    counts={}
    for case,record in sealed.items():
        assert record["current_corner_normals_preserved"] and not record["editing_authority"]
        actual=[set(x["proposed_readonly_corners"]) for x in record["nominations"]]
        counts[case]=[len(s) for s in actual]
        if case=="face":
            assert actual[0]==hidden and not any(actual[1:])
        else:
            assert not any(actual)
    return {"retrospective_readonly":True,"visible_rows_at_each_actual_nomination":counts,
            "first_damaged_seed_exactly_matches_18_separately_scored_rows":True}


if __name__ == "__main__":
    result={"source":source(),"wind":wind(),"face":face(),"models":{k:model(k) for k in ("s01","s02")},
            "readonly_corner_selection":current_only_corner_selection()}
    (OUT/"REVIEW.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(result,ensure_ascii=False))
