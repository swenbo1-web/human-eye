"""Verify the 025 handoff against Git, original MCP/App frames and saved native coordinates."""
import argparse
import base64
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
import tarfile

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"m6_dent_measure_view_023_review"))
from check_consumer import model_turn, photo
from verify_delivery import blob_id, git, hash_file, read, trees

BASE = "dbfdac1f9f860d25fa99e6db851a2a90ead253d7"
NEW = "8fb8c5bf440548518543c8417f6c7f799f371fc6"
DELIVERY = "857aa2b9de859980562ee4392a5a876e6b44e9ef"
FOLDER = "verification/m6_plugin_refine_visible_change_025"


def checked(pin):
    p = Path(pin["path"])
    assert p.stat().st_size == pin["bytes"] and hash_file(p) == pin["sha256"], p
    return p


def files(raw,repo):
    p = raw/"RAW_INVENTORY.json"
    digest = hash_file(p)
    assert digest == "ac94780e8625e17e53f144c9140abfd0c2238b888fba0a54e13aed48bd1ca69b"
    manifest = read(p)
    seen = set()
    total = 0
    for row in manifest["files"]:
        path = checked(row).resolve()
        assert path.is_relative_to(raw) and path == (raw/row["relative"]).resolve() and path not in seen
        seen.add(path)
        total += row["bytes"]
    assert len(seen)==manifest["entries"] and total==manifest["file_bytes"]
    handoff = read(repo/FOLDER/"HANDOFF.json")
    assert all(checked(pin).resolve() in seen for pin in handoff["artifacts"].values())
    identity = {}
    for name,commit in (("baseline",BASE),("candidate",NEW)):
        product = read(raw/name/"PRODUCT.json")
        assert product["commit"]==product["product"]["commit"]==commit
        tree = trees(repo,commit)
        ids = product["product"]["identity"]
        with tarfile.open(checked(product["archive"])) as archive:
            for src in ids["source_files"]:
                path = src["path"]
                data = archive.extractfile(path).read()
                assert sha256(data).hexdigest()==src["sha256"] and blob_id(data)==tree[path]
                assert (raw/name/"src"/path).read_bytes()==data
        identity[name] = {"commit":commit,"source_hash":ids["source_sha256"],"files":len(ids["source_files"])}
    assert git(repo,"rev-parse",DELIVERY+"^").decode().strip()==NEW
    tree = trees(repo,DELIVERY)
    changed = git(repo,"diff","--name-only",NEW,DELIVERY).decode().splitlines()
    assert all(p.startswith(FOLDER+"/") and blob_id((repo/p).read_bytes())==tree[p] for p in changed)
    return {"manifest":digest,"count":len(seen),"bytes":total,"git_sources":identity,"handoff_pins":len(handoff["artifacts"])}


def grid(pin):
    with np.load(checked(pin),allow_pickle=False) as a:
        return {k:a[k] for k in ("world","matrix","triangles","polygons","loops")}


def geometry(raw):
    leaf = raw/"face_engineering_001"
    frozen = read(leaf/"FROZEN.json")
    row = frozen["row"]
    reg = read(checked(row["registration"]))
    prior = raw.parent/"M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024/measured_face_engineering_002/face_measured"
    grids = {"before":grid(row["before_native"]["arrays"]),"normal":grid(row["scoring_normal_native"]["arrays"]),
             "light": grid(read(prior/"RESULT.json")["independent_native_read"]["arrays"]),
             "moderate": grid(read(leaf/"INDEPENDENT_SCORE.json")["scoring_reopen"]["arrays"])}
    reference = grids["normal"]
    for data in grids.values():
        for k in ("matrix","triangles","polygons","loops"):
            assert np.array_equal(data[k],reference[k])
    regdir = np.asarray(reg["view_direction_outward"],float)
    regdir /= np.linalg.norm(regdir)
    scale = 1000*reg["units_m"]
    normal = reference["world"]
    measure = read(leaf/"BEFORE.json")["business"]
    same = np.all(normal==grids["before"]["world"],axis=1)
    mask = np.zeros(len(normal),bool)
    region = np.zeros_like(mask)
    for r in measure["points"]:
        region[r["vertex"]] = True
        if r["zone"]=="permitted_write_region" and r["classification"]!="unmatched":
            mask[r["vertex"]] = True
    tri = reference["triangles"]
    all_edges = np.unique(np.sort(tri[:,[[0,1],[1,2],[2,0]]].reshape(-1,2),axis=1),axis=0)
    ia,ib = all_edges.T
    ref_edges = np.linalg.norm(grids["before"]["world"][ia]-grids["before"]["world"][ib],axis=1)
    full = tri[np.all(region[tri],axis=1)]
    x,y,z = np.moveaxis(normal[full]*scale,1,0)
    area = np.linalg.norm(np.cross(y-x,z-x),axis=1)/2
    weights = np.bincount(full.ravel(),weights=np.repeat(area/3,3),minlength=len(normal))
    tol = measure["classification_threshold_mm"]
    bary = np.array(reg["barycentric"])
    ids = reg["source_vertices"]
    assert np.isclose(np.sum(bary),1) and np.all(bary>=0)
    result = {}
    for label,receipt in (("before","BEFORE"),("light","LIGHT_MEASURE"),("moderate","ACTIVE_MEASURE")):
        pts = grids[label]["world"]
        error = (normal-pts)*scale
        signed = error @ regdir
        delta = pts-grids["before"]["world"]
        moved = np.any(delta!=0,axis=1)
        assert not (np.any(moved&same) or np.any(moved&~mask) or any(moved[indices].any() for indices in reg["hard_regions"].values()))
        measured = read(leaf/(receipt+".json"))["business"]
        assert abs(measured["target_depth_mm"]-float(bary@signed[ids]))<1e-9
        for r in measured["points"]:
            if r["vertex"] in ids or mask[r["vertex"]]:
                assert abs(r["signed_target_mm"]-signed[r["vertex"]])<1e-8
        result[label] = {"remaining_center_mm":float(bary@signed[ids]),"rms_mm":float(np.sqrt(np.mean(np.sum(error[mask]**2,axis=1)))),
                         "under_count":int((mask&(signed>tol)).sum()),"under_area_mm2":float(weights[mask&(signed>tol)].sum()),
                         "over_count":int((mask&(signed<-tol)).sum()),"peak_shift_mm":float(np.linalg.norm(delta*scale,axis=1).max()),
                         "edge_gradient":float(np.max(np.linalg.norm(delta[ia]-delta[ib],axis=1)/np.maximum(ref_edges,1e-12))),
                         "moved_vertices":int(moved.sum())}
    reopened = read(leaf/"REOPENED_MEASURE.json")["business"]
    active = read(leaf/"ACTIVE_MEASURE.json")["business"]
    assert reopened["target_depth_mm"]==active["target_depth_mm"] and reopened["statistics"]==active["statistics"]
    saved = read(raw/"runtime/formal_001/s05/ACTUAL_DELIVERY.json")
    checked(saved["file"])
    readback = saved["reopen"]["verification"]["readback"]
    eng = read(leaf/"VERIFICATION_FIRST.json")["body"]["verification"]["readback"]
    for tag in ("evaluated_geometry_sha256","shape_key_coordinate_sha256","base_geometry_sha256_from_zero_weight","restored_geometry_sha256"):
        assert readback[tag]==eng[tag]
    assert all(readback["checks"].values()) and readback["pid"]!=saved["reopen"]["save_receipt"]["saved_host_pid"]
    phys = read(leaf/"PHYSICAL_REVIEW.json")["business"]["checks"]["contact_and_face_orientation"]
    assert phys["flips"]["fail_count"]==phys["contacts"]["new_penetration_count"]==phys["contacts"]["unknown_pair_count"]==0
    # This registration uses square orthographic renders cropped without rescaling.
    # Cropping changes the image origin, leaving displacements in raw pixels unchanged.
    view = read(leaf/"VIEW.json")["business"]
    cameras = {}
    for img in view["images"]:
        if not img["role"].endswith("_before"):
            continue
        cam = img["camera"]
        size, height = cam["full_resolution"]
        assert size==height
        rot = np.asarray(cam["world_camera"])[:3,:3]
        def project_vector(v):
            return (np.linalg.solve(rot,v)[:2] * [1.,-1.]) * size/cam["scale"]
        pixels = project_vector(regdir/scale)
        actual_shift = bary @ (grids["moderate"]["world"][ids]-grids["light"]["world"][ids])
        cameras[img["role"]] = {"px_per_outward_mm":float(np.linalg.norm(pixels)),
                               "actual_light_to_moderate_px":float(np.linalg.norm(project_vector(actual_shift)))}
    return {"stages":result,"tolerance_mm":tol,"same_writable":int(mask.sum()),"all_normal":int(same.sum()),
            "single_moderate_cap_mm":frozen["strength_caps_mm"]["moderate"],"model_file_equals_independently_scored_mesh":True,
            "checks":readback["checks"],"changed_faces_checked":phys["flips"]["checked"],
            "native_orthographic_anchor_projections":cameras}


def first_phrase(stream,phrase,start):
    clocks = []
    for group in stream.values():
        shown=""
        for when,s in group:
            shown+=s
            if phrase in shown:
                clocks.append(when)
                break
    assert clocks, phrase
    return (min(clocks)-start)/1e6


def decode(block):
    with Image.open(BytesIO(base64.b64decode(block["data"]))) as img:
        return np.array(img.convert("RGB"))


def calls(leaf):
    items=[]
    for row in read(leaf/"BUDGET.json")["requests"]:
        wire=leaf/"service_wire"/str(row["wrapper_pid"])
        key=str(row["request_id"])
        with (wire/"IN.jsonl").open("rb") as f:
            request, = [json.loads(line) for line in f if sha256(line).hexdigest()==row["sha256"]]
        with (wire/"OUT.jsonl").open("rb") as f:
            response, = [m["result"] for line in f if str((m:=json.loads(line)).get("id"))==key]
        assert str(request["id"])==key
        content = response["content"]
        meta=json.loads(content[0]["text"])
        photos={}
        for rec in meta.get("images",[]):
            block=content[rec["content_index"]]
            pin=photo(block["data"])
            assert pin==(rec["sha256"],rec["bytes"],rec["width"],rec["height"])
            photos[rec["role"]]=(pin,block)
        assert len(photos)==sum(b["type"]=="image" for b in content)
        items.append((request["params"]["arguments"],meta,photos))
    return items


def consumers(raw):
    slots={}
    totals=Counter()
    result=read(raw/"runtime/formal_audit_001/SCORES.json")
    batch=read(raw/"runtime/formal_001/RESULT.json")
    for score in result["slots"]:
        key=score["id"]
        leaf=raw/"runtime/formal_001"/key
        entry=read(leaf/"RESULT.json")
        turn=read(leaf/"turn_1/TURN.json")
        assert entry["observed_turn_submissions"]==1 and entry["gui_close"]["status"]=="pass"
        assert not entry["app_close"]["pids"] and entry["app_close"]["readers_joined"]
        frames,visible,_,usage,errors=model_turn(leaf,entry,turn)
        rows=calls(leaf)
        views=[(m,imgs) for _,m,imgs in rows if imgs]
        # The model can emit pictures from two ordinary replies together in one app event.
        assert [p for _,pins in frames for p in pins]==[v[0] for _,pics in views for v in pics.values()]
        for field in ("inputTokens","cachedInputTokens","outputTokens","reasoningOutputTokens"):
            assert usage[field]==turn["token_usage"][-1]["tokenUsage"]["total"][field]
            totals[field]+=usage[field]
        phases={}
        for metric, field in [("wrong_first_phrase","first_wrong_location_ms"),("location_phrase","first_locating_statement_ms"),("choice_phrase","choice_seen_ms")]:
            if score.get(metric):
                clock=first_phrase(visible,score[metric],turn["posted_ns"])
                assert abs(clock-score[field])<.01
                phases[metric+"_s"]=clock/1000
        if score["status"]=="fail":
            assert any("Bad Request" in e["message"] and not e["will_retry"] for e in errors)
            assert turn["final"] in ("",None) and len(views)==1
        rejected=[{"operation":a["op"],"fields":sorted(a),"reason":m["error"]} for a,m,_ in rows if m.get("error")]
        slots[key]={"arm":score["arm"],"task":score["case"],"terminal":turn["status"],"first_view_roles":list(views[0][1]),
                    "first_hashes":[p[0][0] for p in views[0][1].values()],
                    "first_png_bytes":sum(p[0][1] for p in views[0][1].values()),
                    "service_groups":[len(pics) for _,pics in views],"model_groups":[len(pins) for _,pins in frames],
                    "total_images":sum(len(v) for _,v in frames),"total_png_bytes":sum(p[1] for _,v in frames for p in v),
                    "arrivals_s":[(t-turn["posted_ns"])/1e9 for t,_ in frames],"observed_text_times":phases,
                    "rejected":rejected,"requests":len(rows)}
        if key=="s02":
            first,imgs=views[0]
            x0,y0,x1,y1=first["impact"]["window"]["crop_xyxy"]
            variants=[]
            for role in ("before","preview"):
                palette=decode(views[-1][1]["portrait_"+role][1])
                target=decode(imgs["impact_"+role][1])
                assert np.array_equal(target,palette[y0:y1,x0:x1])
                variants.append(target.astype(np.int16))
            differences=np.max(abs(variants[1]-variants[0]),axis=2)
            assert x1<palette.shape[1]/2 and first["side_guide"]["screen_left"]=="character_right"
            slots[key]["source_window"]={"full_wh":[palette.shape[1],palette.shape[0]],"rect_xyxy":[x0,y0,x1,y1],
                                        "pixels_at_least_10":int((differences>=10).sum()),
                                        "max_channel_change":int(differences.max()),"screen_side":"left","registered_character_side":"right"}
        if key=="s03":
            _,imgs=views[0]
            left,right=(decode(imgs["front_"+role][1]).astype(np.int16) for role in ("before","preview"))
            differences=np.max(abs(left-right),axis=2)
            slots[key]["front_rgb"]={"changed_pixels":int(np.count_nonzero(differences)),"max_change":int(differences.max())}
            assert differences.max()==3 and np.count_nonzero(differences)==11
    assert slots["s01"]["first_hashes"]==slots["s04"]["first_hashes"]
    assert dict(totals)=={k:result["usage_sums"]["raw"][k] for k in totals}
    return {"slots":slots,"png_bytes":sum(v["total_png_bytes"] for v in slots.values()),
            "images":sum(v["total_images"] for v in slots.values()),"last_raw_usage":dict(totals),
            "wall_s":batch["elapsed_ns"]/1e9}


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("raw",type=Path)
    ap.add_argument("repo",type=Path)
    ap.add_argument("output",type=Path)
    a=ap.parse_args()
    r=a.raw.resolve(strict=True)
    record={"delivery":files(r,a.repo),"face":geometry(r),"model":consumers(r)}
    a.output.write_text(json.dumps(record,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
