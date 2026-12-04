"""Recompute 073 results from immutable startup sources, raw frames, native arrays and PNGs."""
import base64
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

from surface_probe import GEOMETRY, LIVE, OUTPUT, ROOT, native_masks, record


MANIFEST = "f5221b7034701ae0168ac1a3f8374dd18249827490ccc6580941ff4cb7d81eed"
FULL = "1e474096f2a661aa349fdd26f3be6ee662d0f406"
FINAL = "725668b89a0222b5b7cffc951dee2f93db3e4424"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify_sources():
    inventory = ROOT / "RAW_INVENTORY.json"
    assert sha(inventory) == MANIFEST
    catalog = record(inventory)
    seen = set()
    total = 0
    for row in catalog["files"]:
        path = (ROOT / row["relative"]).resolve()
        assert path == Path(row["path"]).resolve() and path.is_relative_to(ROOT.resolve()) and path not in seen
        assert path.stat().st_size == row["bytes"] and sha(path) == row["sha256"]
        total += row["bytes"]
        seen.add(path)
    assert len(seen) == catalog["entries"] == 2514 and total == catalog["file_bytes"]
    products = []
    for sub, rev in (("candidate_002", FULL), ("candidate_003", FINAL)):
        root = ROOT / sub
        product = record(root / "PRODUCT.json")["product"]
        assert product["commit"] == rev
        listing = subprocess.check_output(["git","ls-tree","--full-tree","-rz",rev],cwd=OUTPUT)
        blobs = {name.decode():meta.split()[-1].decode() for meta,name in
                 (line.split(b"\t",1) for line in listing.rstrip(b"\0").split(b"\0"))}
        files = product["identity"]["source_files"]
        for row in files:
            data = (root / "src" / row["path"]).read_bytes()
            git_blob = hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
            assert git_blob == blobs[row["path"]] and hashlib.sha256(data).hexdigest() == row["sha256"]
        products.append({"git_commit":rev, "checked_loaded_sources":len(files)})
    return {"files":len(seen),"bytes":total,"inventory_sha256":MANIFEST,"products":products}


def check_donors():
    scope = record(GEOMETRY / "fixture_001/public/EDIT_SCOPE.json")
    bound = record(LIVE / "BIND.json")["value"]
    real = record(LIVE / "ACTUAL_TRIAL.json")["value"]["surface_estimate"]
    with np.load(GEOMETRY / "current_native_001/NATIVE.npz") as native:
        points, faces = native["world_mm"], native["faces"]
    _, movable, _ = native_masks(points, faces, bound, real)
    axis = np.array(bound["outward_world"])
    xy = (points - np.array(bound["anchor_world"])*1000)[:, :2]
    radius = np.linalg.norm(xy,axis=1)
    annulus = np.zeros(len(points),bool)
    annulus[scope["support"]] = True
    annulus &= (scope["ring_mm"][0]<=radius) & (radius<=scope["ring_mm"][1])
    sectors = (xy[:,0]>=0).astype(int) + 2*(xy[:,1]>=0)
    assert annulus.sum() == real["fit"]["ring_points"] == 137
    required_faces = (annulus|movable)[faces].any(axis=1)
    donors = []
    expect = real["fit"]["expression_reference"]["sources"]
    for path, row in zip(sorted((GEOMETRY/"fixture_001/public/references").glob("*.npz")), expect, strict=True):
        with np.load(path) as source:
            donor = source["world_mm"]
            assert np.array_equal(source["faces"][required_faces],faces[required_faces])
        held_errors = []
        for i in range(4):
            train = annulus & (sectors!=i)
            test = annulus & (sectors==i)
            p, q = donor[train].mean(0), points[train].mean(0)
            u, _, v = np.linalg.svd((donor[train]-p).T@(points[train]-q))
            rot = u@np.diag([1,1,np.linalg.det(u@v)])@v
            held_errors.extend(abs(((donor[test]-p)@rot+q-points[test])@axis))
        err = float(np.quantile(held_errors,.9))
        assert abs(err-row["withheld_sector_p90_mm"]) < 1e-5
        donors.append({"source":row["source"], "p90_mm":err, "accepted":err<=.55})
    assert sum(r["accepted"] for r in donors)==1
    return {"actual_ring":int(annulus.sum()),"directed_triangles":int(required_faces.sum()), "required_donors":4, "donors":donors}


def image_pixels(path):
    with Image.open(path) as frame:
        return np.asarray(frame.convert("RGB"),dtype=np.int16)


def shading():
    scene = ROOT/"shading/ordinary/ordinary_001/face"
    cold = ROOT/"shading/reopen_001"
    a = record(scene/"ORDINARY_CURRENT_CORNER_SEARCH.json")["value"]["corner_evidence"]["nominations"][0]
    chosen = a["proposed_readonly_corners"]
    with np.load(cold/"disabled.npz") as off, np.load(cold/"enabled.npz") as on, np.load(cold/"restored.npz") as restored:
        for k in on:
            assert np.array_equal(on[k],restored[k])
            if k not in ("encoding","normal"):
                assert np.array_equal(on[k],off[k])
        encoded = np.flatnonzero(np.any(on["encoding"]!=off["encoding"],axis=1))
        native = np.flatnonzero(np.any(on["normal"]!=off["normal"],axis=1))
        assert set(chosen) == set(encoded) == set(native) and len(chosen) == 18
        total_corners, n_vertices = len(on["corners"]), len(on["local"])
    old = ROOT.parent / "M6-PLUGIN-VISIBLE-SEAM-REFERENCE-072/independent"
    result = {}
    for ordinary, view in (("front","front"),("target_angle","oblique")):
        reference = image_pixels(old/"fixture_001/private/healthy"/(view+".png"))
        with np.load(old/"truth_001"/(view+".npz")) as truth:
            x0,y0,x1,y1 = truth["box"]
            mask = np.isin(truth["pixels"],truth["truth_triangles"])
        cells = {}
        for name, state in (("before","disabled"),("preview","enabled")):
            raw = image_pixels(scene/"chosen"/(ordinary+"_"+name+".png"))
            assert np.array_equal(raw, image_pixels(cold/state/(view+".png")))
            diff = np.abs(raw-reference).max(axis=2)
            cells[name] = {"max_rgb_delta_in_target":int(diff[y0:y1,x0:x1][mask].max()),
                           "pixels_above_2_in_target":int((diff[y0:y1,x0:x1][mask]>2).sum()),
                           "whole_frame_max":int(diff.max())}
        result[view] = {"true_visible_pixels":int(mask.sum()), **cells}
    controls = {}
    for name in ("healthy","light"):
        row = record(scene.parent/name/"RESULT.json")
        items = row["discovery"]["corner_evidence"]["nominations"]
        controls[name] = [len(v["proposed_readonly_corners"]) for v in items]
        assert not any(controls[name])
    deliver = record(cold/"READBACK.json")["source"]
    assert sha(Path(deliver["path"]))==deliver["sha256"]
    return {"seed":a["source_triangle"],"actual_corners":chosen,"outside_unchanged":total_corners-len(chosen),
            "mesh_vertices_unchanged":n_vertices,"pictures":result,"control_proposals":controls,"file":deliver}


def separate_garment_case():
    """Scorer-side eligibility only. The old public lead may be used by the runtime."""
    scene = ROOT.parent / "M6-PLUGIN-SCENE-FIND-LOCAL-PULL-017/scene"
    catalog = record(scene/"public/PUBLIC.json")
    for item in catalog["slots"]:
        assert sha(Path(item["blend"]["path"])) == item["blend"]["sha256"]
    mapping = record(scene/"private/TRUTH.json")["state_to_slot"]
    with np.load(scene/"private"/mapping["baseline"]/"native.npz") as base, np.load(scene/"private"/mapping["multi"]/"native.npz") as damaged:
        for key in ("triangles","polygon_ids","loops","polys","edges"):
            assert np.array_equal(base[key],damaged[key])
        delta = (damaged["world"]-base["world"])*1000.
        faces = base["triangles"]
        with np.load(scene/"private/build/DOMAIN.npz") as truth:
            mask = truth["d2"]
            assert np.array_equal(delta[:,0]!=0,mask)
            peak = float(abs(delta[mask,0]).max())
            affected = int(mask[faces].any(axis=1).sum())
    report = record(scene/"private/engineering_score_001_r1/RESULT.json")["source_cases"]["multi"]
    lead = report["independently_qualified_patch_hits"]["d2"][0]
    row = next(c for c in report["candidates"] if c["reference"]==lead)
    assert sha(Path(row["source_reply"]["path"]))==row["source_reply"]["sha256"]
    return {"public_blend_hashes_checked":len(catalog["slots"]), "body_garment_known_lead":lead,
            "source_reply":row["source_reply"]["path"], "historical_matched_witnesses":len(row["actual_patch_displacement_witnesses"]["d2"]),
            "original_control_vertices":len(delta), "same_directed_triangles":len(faces),
            "scorer_only_moved_vertices":int(mask.sum()),"scorer_only_incident_faces":affected,
            "scorer_only_peak_mm":peak, "new_brush_or_target_verified":False}


def messages(path):
    with path.open(encoding="utf8") as stream:
        for line in stream:
            yield json.loads(line)


def consumer():
    root = ROOT / "consumer/app_formal_001/s01"
    turn = record(root/"turn_1/TURN.json")
    ledger = record(root/"COMBINED_BUSINESS_ATTEMPTS.json")
    final = (root/"turn_1/FINAL.txt").read_text(encoding="utf8").strip()
    app_images, delivered_final, selected_text_only = [],False,[]
    for event in messages(root/"app_protocol/RX.jsonl"):
        p = event.get("params",{})
        if p.get("turnId")!=turn["turn_id"] or event.get("method")!="rawResponseItem/completed":
            continue
        item = p["item"]
        if item.get("type")=="message" and item.get("phase")=="final_answer":
            delivered_final = "".join(x.get("text","") for x in item["content"]).strip()==final
        if item.get("type")=="custom_tool_call":
            js = item.get("input","")
            if re.search(r'op\s*:\s*"view_preview"',js):
                selected_text_only.append({"view":re.search(r'view_set\s*:\s*"(\w+)"',js)[1],
                    "selects_only_text":'find(x=>x.type==="text")' in js and not re.search(r'\bimage\s*\(',js)})
        blocks = item.get("output",[])
        if isinstance(blocks,list):
            app_images.extend(b for b in blocks if b.get("type")=="input_image")
    provider = []
    trial_photos = []
    chord = set()

    def walk(v):
        if isinstance(v,dict):
            if "chord_comparison" in v:
                c = v["chord_comparison"]
                if isinstance(c,dict) and c.get("magnitude_mm") is not None:
                    chord.add((c.get("direction"), c["magnitude_mm"]))
            for child in v.values():
                walk(child)
        elif isinstance(v,list):
            for child in v:
                walk(child)
    for f in (root/"service_wire").glob("*/OUT.jsonl"):
        operations = {x["id"]:x["params"].get("arguments",{}).get("op") for x in messages(f.parent/"IN.jsonl")
                      if x.get("method")=="tools/call"}
        for event in messages(f):
            for b in event.get("result",{}).get("content",[]):
                if b.get("type")=="image":
                    png = base64.b64decode(b["data"],validate=True)
                    with Image.open(io.BytesIO(png)) as im:
                        im.load()
                    digest = hashlib.sha256(png).hexdigest()
                    provider.append(digest)
                    if operations.get(event.get("id"))=="view_preview":
                        trial_photos.append(digest)
                elif b.get("type")=="text":
                    try:
                        walk(json.loads(b["text"]))
                    except json.JSONDecodeError:
                        continue
    assert delivered_final and len(provider)==10 and len(trial_photos)==8 and len(set(trial_photos))==6 and not app_images
    assert len(selected_text_only)==2 and all(x["selects_only_text"] for x in selected_text_only)
    docs = []
    for found in re.findall(r"\]\((D:/[^)]+\.png)\)",final,re.I):
        path = Path(found)
        assert path.resolve().is_relative_to((root/"delivery").resolve()) and sha(path) in provider
        with Image.open(path) as im:
            im.load()
        docs.append({"file":path.name,"sha256":sha(path)})
    assert len(docs)==2 and not list((root/"delivery").glob("*.blend"))
    return {"attempts":len(ledger["attempts"]), "actual_forwarded":ledger["forwarded"],"cap":ledger["registered_cap"],
            "two_view_requests":selected_text_only,"all_service_png_blocks":len(provider),"trial_view_png_blocks":len(trial_photos),"distinct_png":len(set(provider)),
            "actual_model_images":len(app_images),"final_openable_before_links":docs, "shape_chord":sorted(chord),
            "reversed_in_actual_final":"0.204 mm 浅凹" in final,"saved":False,
            "answer_s":(turn["final_ns"]-turn["posted_ns"])/1e9}


if __name__ == "__main__":
    result = {"inventory":verify_sources(),"geometry_donors":check_donors(),"shading":shading(),"formal":consumer(),
              "other_surface_feasibility":separate_garment_case()}
    (OUTPUT/"REVIEW.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8", newline="\n")
    print("verified", result["inventory"]["files"], result["geometry_donors"]["actual_ring"], result["shading"]["outside_unchanged"],
          result["formal"]["actual_model_images"])
