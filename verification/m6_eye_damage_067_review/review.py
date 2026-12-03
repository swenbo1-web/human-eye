"""Independently read the original client traffic, Blender arrays and frozen 067 inputs."""

import base64
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067")
OLD = ROOT.parent / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066"
PINS = {"candidate_repair_001": "871797d91558d135512e8775002699083aa1461a",
        "vision/candidate_001": "c535434384eeb63517c3edb92f4a82332c725bfb"}
SHA = "a4b3afe8b47a64fb3d1fa96fefa7b0dd72500247c7853c3238f783aed223eaac"


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def frames(p):
    with p.open("rb") as f:
        for line in f:
            yield json.loads(line)


def integrity():
    manifest = ROOT / "RAW_INVENTORY.json"
    assert digest(manifest) == SHA
    paths, size = set(), 0
    for entry in read(manifest)["files"]:
        p = (ROOT / entry["relative"]).resolve()
        assert p not in paths and p.is_relative_to(ROOT) and p == Path(entry["path"]).resolve()
        assert p.stat().st_size == entry["bytes"] and digest(p) == entry["sha256"]
        paths.add(p)
        size += entry["bytes"]
    products = {}
    for lane, rev in PINS.items():
        folder = ROOT / lane
        product = read(folder / "PRODUCT.json")["product"]
        assert product["commit"] == rev
        tree = subprocess.check_output(["git","ls-tree","--full-tree","-rz",rev],cwd=HERE)
        rows = (s.split(b"\t",1) for s in tree.rstrip(b"\0").split(b"\0"))
        git = {name.decode(): head.split()[-1].decode() for head,name in rows}
        entries = product["identity"]["source_files"]
        for entry in entries:
            data = (folder / "src" / entry["path"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
            assert hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest() == git[entry["path"]]
        products[lane] = {"revision":rev,"source_files_verified":len(entries),
                          "source_sha256":product["identity"]["source_sha256"]}
    return {"files":len(paths),"bytes":size,"manifest_sha256":SHA,"products":products}


def native_points():
    catalog = read(ROOT / "points/QUALIFICATION_001.json")
    earlier = read(HERE.parent / "m6_eye_surface_066_review/NATIVE_READBACK.json")
    closure = []
    for case in catalog["cases"]:
        normal = lambda lane: read(Path(case["evidence"][lane]["path"]))["value"]["point_checks"]
        for a,b,old in zip(normal("A"),normal("B"),earlier[case["slot"]],strict=True):
            assert "source" not in a and not old["original_got_witness"]
            witness, = old["verified_options"]
            assert b["front_xy"] == old["xy"] and b["first_front"]["polygon"] == old["polygon"]
            assert b["source"]["native_triangle"] == witness["triangle"]
            assert max(abs(np.asarray(b["source"]["barycentric"])-witness["independent_weights"])) < 1e-5
            closure.append(b["source"]["world_closure_mm"])
    controls = {k:read(Path(v["ordinary"]["path"]))["value"] for k,v in catalog["controls"].items()}
    assert controls["EDGE"]["point_checks"][0]["status"] == "unknown_native_triangle"
    assert controls["FOREGROUND"]["point_checks"][0]["status"] == "unknown_front_layer"
    assert not controls["FRAME"]["executed"] and len(closure) == 8 and max(closure) < .002
    return {"unambiguous_native_triangles":len(closure),"largest_closure_mm":max(closure)}


def vision():
    answers = {}
    frozen = read(ROOT / "vision/private_score/freeze_001/SCORING.json")
    catalog = read(ROOT / "vision/private_score/ACTUAL_067.json")["cases"]
    for slot,annotation in frozen["masks"].items():
        folder = ROOT / f"vision/formal/gated_001/{slot}"
        optics = ROOT / f"vision/rasters/near_001/{slot}"
        known = {digest(optics / f"{k}.png"):k for k in ("front","oblique_a","oblique_b","neutral")}
        with Image.open(annotation["path"]["path"]) as im:
            mask = (np.asarray(im)>0) & np.load(annotation["first_hit_skin_mask"]["path"])
        with Image.open(optics / "front.png") as im:
            assert mask.shape == im.size == (1440,1440)
        ids = [read(folder/f"turn_{n}/TURN.json")["turn_id"] for n in (1,2)]
        seen = [[],[]]
        actual_points = {}
        for event in frames(folder/"app_protocol/RX.jsonl"):
            if event.get("method") != "rawResponseItem/completed":
                continue
            params = event["params"]
            turn = ids.index(params["turnId"])
            item = params["item"]
            content = item.get("content") or item.get("output") or []
            if not isinstance(content,list):
                continue
            for part in content:
                if part.get("type") == "input_image":
                    data = base64.b64decode(part["image_url"].split(",",1)[1],validate=True)
                elif part.get("type") == "image" and part.get("mimeType") == "image/png":
                    data = base64.b64decode(part["data"],validate=True)
                else:
                    if part.get("type") in ("text","input_text"):
                        message = part.get("text","")
                        start = re.search(r'\{\s*"status"\s*:\s*"source_bound_native_view"',message)
                        if start:
                            payload = json.JSONDecoder().raw_decode(message[start.start():])[0]
                            if payload.get("point_checks"):
                                actual_points[item["call_id"]] = payload["point_checks"]
                    continue
                h = hashlib.sha256(data).hexdigest()
                seen[turn].append((item.get("call_id"),known.get(h),h))
        assert [s[1] for s in seen[0]] == ["front"]
        raw_final = (folder/"turn_1/FINAL.txt").read_text(encoding="utf8")
        assert raw_final.strip() == catalog[slot]["first"]["final"].strip()
        boxes = []
        for rect in re.findall(r"\[\s*([\d.,，\s]+?)\s*\]",raw_final):
            terms = re.split(r"\s*[,，]\s*",rect.strip())
            if len(terms) != 4:
                continue
            a,b,c,d = map(float,terms)
            x,y,xx,yy = math.floor(a*1440),math.floor(b*1440),math.ceil(c*1440),math.ceil(d*1440)
            overlap, area = int(mask[y:yy,x:xx].sum()),(xx-x)*(yy-y)
            boxes.append({"normalized_box":[a,b,c,d],"known_overlap_pixels":overlap,"box_area_pixels":area,
                          "recall_known":overlap/int(mask.sum()) if mask.any() else None,"precision_known":overlap/area})
        assert [b["known_overlap_pixels"] for b in boxes] == [b["visible_target_in_box"] for b in catalog[slot]["first"]["boxes"]]
        full = {call for call in actual_points if {"oblique_a","oblique_b","neutral"} <= {s[1] for s in seen[1] if s[0]==call}}
        assert full == set(catalog[slot]["independent_actual_model_points"])
        readings = []
        rows,columns = np.where(mask)
        for call in sorted(full):
            for value in actual_points[call]:
                source = value.get("source",{})
                x,y = (int(1440*z) for z in value["front_xy"])
                record = {"xy":value["front_xy"],"status":value["status"],"triangle":source.get("native_triangle"),
                          "geometric_vs_shading_normal_deg":source.get("geometric_vs_shading_normal_deg"),
                          "nearest_known_target_px":float(np.hypot(columns-x,rows-y).min()) if len(rows) else None}
                if slot=="s02" and source:
                    with np.load(ROOT/"independent/score_001/face_tight_base/NATIVE.npz") as now, np.load(ROOT/"independent/score_001/face_private_healthy/NATIVE.npz") as base:
                        triangle = now["faces"][record["triangle"]]
                        assert np.array_equal(triangle,base["faces"][record["triangle"]])
                        weights = np.asarray(source["barycentric"])
                        current,healthy = (weights @ v["world"][triangle] for v in (now,base))
                        assert np.linalg.norm(current-source["world"])*1000 < .002
                        record["paired_same_material_displacement_mm"] = float(np.linalg.norm(current-healthy)*1000)
                readings.append(record)
        answers[slot] = {"first_image":seen[0][0][2],"boxes":boxes,"known_pixels":int(mask.sum()),
                         "supplement_image_count":len(seen[1]),"supplement_images":[s[1] or "other" for s in seen[1]],
                         "same_call_with_registered_data_and_three_originals":bool(full),"source_readings":readings}
    return answers


def repair():
    results = {}
    for case in ("face_tight","face_wide","face_normal","face_light","wind","chipow"):
        folder = ROOT / "ordinary/physical_001" / case
        def qa(name):
            marker = read(folder/name)["response"]["result"]["result"].strip()
            assert marker.startswith("QA021=")
            return json.loads(marker.removeprefix("QA021="))
        before = qa("BEFORE_NATIVE.json")
        assert before==qa("AFTER_READONLY_ASSESSMENT.json")==qa("AFTER_PREVIEW_REFUSAL.json")
        tx = {q["id"]:q for q in frames(folder/"production/TX.jsonl") if "id" in q}
        rx = {q["id"]:q for q in frames(folder/"production/RX.jsonl") if "id" in q}
        values = []
        for n,op,file in ((5,"assess_eye_damage","READONLY_DAMAGE_ASSESSMENT"),(6,"preview","PREVIEW")):
            assert tx[n]["params"]["arguments"]["op"]==op
            v = json.loads(rx[n]["result"]["content"][0]["text"])
            assert v == read(folder/(file+".json"))["value"]
            values.append(v)
        assessment,preview = values
        assert assessment["read_only"] and not preview["wrote_shape_key"] and preview["status"]=="no_repair"
        assert not list((folder/"delivery").glob("*.blend"))
        estimate = assessment["surface_estimate"]
        data = estimate["damage_discrimination"]
        assert data == preview["surface_estimate"]["damage_discrimination"]
        results[case] = {k:data[k] for k in ("authorized_test_sites","verified_two_scale_sites","supported_components","decision_reasons")}
        results[case].update(considered=estimate.get("considered_native_vertices"), proposed=estimate.get("proposed_native_vertices"),
              prelimit_peak_mm=estimate.get("prelimit_peak_mm"), active_mesh_sha256=before["evaluated"],
              status=preview["status"], reason=preview["reason"], native_state_preserved=True)
        if case in ("face_tight","face_wide"):
            with np.load(ROOT / f"independent/score_001/{case}_base/NATIVE.npz") as current, np.load(OLD/f"independent/score_all_002/before_{case}/NATIVE.npz") as prior:
                assert all(np.array_equal(current[k],prior[k]) for k in ("world","points","faces","loops"))
                entry = read(ROOT/"fixtures/intake_002/public/PUBLIC.json")["lanes"][case]
                reg = read(Path(entry["registration"]["path"]))
                with np.load(ROOT/"independent/score_001/face_private_healthy/NATIVE.npz") as ref:
                    deviation = np.linalg.norm(current["world"]-ref["world"],axis=1)*1000*reg["units_m"]
                    unmarked = np.isin(np.arange(len(deviation)),reg["transition_vertices"]) & ~np.isin(np.arange(len(deviation)),reg["source_vertices"])
                    results[case]["unmarked_transition_within_registered_scope_above_mm"] = {
                        str(t):int(np.count_nonzero(unmarked & (deviation>t))) for t in (.001,.006,.15,.5)}
    assert results["face_normal"]["active_mesh_sha256"] == results["face_light"]["active_mesh_sha256"]
    reg = read(ROOT / "fixtures/intake_002/public/CHIPOW_OWNER_REGISTRATION.json")
    with np.load(ROOT/"independent/score_001/chipow_base/NATIVE.npz") as damaged,np.load(ROOT/"fixtures/intake_002/private_holdout_builder/PRIVATE_TRUTH.npz") as healthy:
        displacement = np.linalg.norm(damaged["world"]-healthy["world"],axis=1)*1000*reg["units_m"]
        moved = np.flatnonzero(displacement>0)
        region = np.isin(damaged["faces"],moved).any(axis=1) & ~np.isin(damaged["faces"],reg["source_vertices"]).any(axis=1)
        effective = np.isin(damaged["faces"],np.flatnonzero(displacement>.001)).any(axis=1)
        results["chipow"].update(fixture_changed_vertices=len(moved),fixture_peak_mm=float(displacement.max()),
                               unmarked_faces_incident_to_any_displacement=int(region.sum()),
                               unmarked_faces_incident_to_displacement_above_0p001mm=int(np.count_nonzero(region & effective)))
    return results


if __name__ == "__main__":
    result = {"inventory_and_loaded_sources":integrity(),"probe":native_points(),"vision":vision(),"ordinary_repair":repair()}
    print(json.dumps(result,indent=2,allow_nan=False))
