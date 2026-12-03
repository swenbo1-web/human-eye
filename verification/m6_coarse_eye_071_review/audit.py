"""Verify 071 from the immutable native arrays, optical pixels and live client records."""
import base64
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
RUN = Path("D:/HumanEye/runs/M6-PLUGIN-COARSE-EYE-CAUSE-071").resolve()
PRODUCT = "007a98965a03066050cb35331814bde14c5037ee"
MANIFEST = "5e958dbfe18e33bec98ba171a467990686f644ce8741d0a5172e16f3982f74dc"


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inventory():
    manifest = RUN / "RAW_INVENTORY.json"
    assert digest(manifest) == MANIFEST
    doc = load(manifest)
    files, total = set(), 0
    for row in doc["files"]:
        p = (RUN / row["relative"]).resolve()
        assert p.is_relative_to(RUN) and p == Path(row["path"]).resolve() and p not in files
        assert p.stat().st_size == row["bytes"] and digest(p) == row["sha256"]
        files.add(p)
        total += row["bytes"]
    assert len(files) == doc["entries"] == 3966 and total == doc["file_bytes"]
    product = load(RUN/"candidate_002/PRODUCT.json")["product"]
    assert product["commit"] == PRODUCT
    tree = subprocess.check_output(["git","ls-tree","--full-tree","-rz",PRODUCT],cwd=HERE)
    bindings = {p.decode():h.split()[-1].decode() for h,p in
                (line.split(b"\t",1) for line in tree.rstrip(b"\0").split(b"\0"))}
    rows = product["identity"]["source_files"]
    for row in rows:
        b = (RUN/"candidate_002/src"/row["path"]).read_bytes()
        assert hashlib.sha256(b).hexdigest() == row["sha256"]
        assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest() == bindings[row["path"]]
    return {"files":len(files),"bytes":total,"inventory_sha256":MANIFEST,"source_files":len(rows),"product":PRODUCT,
            "source_sha256":product["identity"]["source_sha256"]}


def capture(key):
    group = {"f01":"face_capture_003","f02":"face_capture_003"}.get(key)
    if group is None:
        group = "blind_capture_001" if key.startswith("f") else "known_capture_003"
    directory = RUN/"rank"/group/key
    with np.load(directory/"ARRAYS.npz",allow_pickle=False) as z:
        return {k:z[k] for k in z.files}, load(directory/"VISIBILITY.json")


def loop_normals(arrays):
    ids = arrays["loops"].ravel()
    out = np.zeros((int(ids.max())+1,3))
    out[ids] = arrays["triangle_corner_normals_world"].reshape(-1,3)
    return out


def independent_rank(key, geometry_ref, normals_ref):
    arr, obs = capture(key)
    tri, xyz = arr["triangles"], arr["points_world_mm"]
    changed = np.zeros(len(tri),dtype=bool)
    if geometry_ref:
        before,_ = capture(geometry_ref)
        assert np.array_equal(arr["triangles"], before["triangles"]) or np.array_equal(arr["polygons"],before["polygons"])
        displacement = np.linalg.norm(xyz-before["points_world_mm"],axis=1)
        changed |= (displacement[tri] > .008).any(1)
    if normals_ref:
        before,_ = capture(normals_ref)
        n, r = loop_normals(arr), loop_normals(before)
        dp = np.einsum("ij,ij->i", n, r)
        delta = np.degrees(np.arctan2(np.linalg.norm(np.cross(n,r),axis=1),dp))
        changed |= (delta[arr["loops"]] > .05).any(1)
    changed &= arr["material_index"] == 0
    tri_xyz = xyz[tri]
    areas = np.linalg.norm(np.cross(tri_xyz[:,1]-tri_xyz[:,0],tri_xyz[:,2]-tri_xyz[:,0]),axis=1)*.5
    screen = arr["screen_xy"][tri]
    lo, hi = screen.min(1),screen.max(1)
    inside = np.zeros(len(tri),dtype=bool)
    for side in obs["coverage"].values():
        box = side["front_extent_px"]
        inside |= ((hi >= box[:2]) & (lo <= box[2:])).all(1)
    paired = {x["row"]:x["area_px2"] for x in obs["seeds"] if x["front_visible"] and x["oblique_visible"]}
    mass = sum(v for k,v in paired.items() if changed[k])
    prior = load(RUN/"rank/science_001/SCORES.json")[key]
    assert np.isclose(mass,prior["truth"]["paired_sampled_skin_damage_px2"])
    assert np.isclose(areas[changed].sum(),prior["truth"]["total_native_triangle_area_mm2"])
    assert np.isclose(areas[changed & ~inside].sum(),prior["truth"]["confirmed_outside_coarse_bands_triangle_area_mm2"])
    lock = load(RUN/"rank/science_001/locked_predictions"/(key+".json"))
    arms={}
    for a in ("A","B"):
        arm=lock[a]
        patches=arm["candidates"]
        selected={v for patch in patches for v in patch["patch_faces"]}
        hits=sum(paired[v] for v in selected if changed[v])
        assert len(patches)<=3 and sum(p["area_px2"] for p in patches)<=.25*arm["front_visible_area_px2"]+1e-6
        assert np.isclose(hits,prior[a]["damage_sample_mass_inside_px2"])
        assert all(not x["write_permission"] and not x["evidence"]["localized_defect_confirmed"] for x in patches)
        arms[a]={"nominees":len(patches),"selected_area_px2":sum(x["area_px2"] for x in patches),
                 "covered_damage_px2":hits,"geometry_or_normal_defect_certifications":0}
    return {"whole_damage_mm2":float(areas[changed].sum()),"definitely_outside_mm2":float(areas[changed & ~inside].sum()),
            "paired_visible_damage_px2":float(mass),"arms":arms}


def wind():
    root=RUN/"wind"
    witnesses=load(root/"witnesses_001/witness/ACTUAL.json")["records"]
    candidates=load(RUN/"ordinary/physical_005/wind/DIAGNOSE.json")["value"]["candidates"]
    with np.load(root/"controls_001/baseline/NATIVE.npz") as z:
        xyz=z["coords"].astype(float) @ z["matrix"][:3,:3].T + z["matrix"][:3,3]
        forensic = [np.array(r["point"]["barycentric"]) @ xyz[z["faces"][r["point"]["triangle"]]] for r in witnesses]
        for p,row in zip(forensic,witnesses):
            assert np.max(np.abs(p-row["point"]["world"]))<1e-9
            assert all(v["first_hit_same_material_point"] for v in row["views"].values())
    d=np.linalg.norm(np.array([x["hit_world_mm"] for x in candidates])[:,None,:]-1000*np.array(forensic),axis=2)
    selected={v for x in candidates for v in x["patch_faces"]}
    assert all(x["point"]["triangle"] not in selected for x in witnesses)
    units=np.array([.2126,.7152,.0722])
    step={}
    for label,folder in [("as_shown","controls_001/baseline"),("repeat","controls_001/repeat"),("moved_light","controls_002/light_shift"),
                         ("geometric_normals","controls_002/no_custom_normal"),("uniform_material","controls_002/uniform_material")]:
        with Image.open(root/folder/"front.png") as im:
            pixels = np.asarray(im.convert("RGB").crop((924,787,925,789)),dtype=float)
        step[label]=float((pixels[1,0]-pixels[0,0]) @ units)
    assert step["repeat"]==step["as_shown"] and step["as_shown"] < -23 and step["geometric_normals"] > 25
    return {"nominations":[x["source_triangle"] for x in candidates],"forensic_triangles":[r["point"]["triangle"] for r in witnesses],
            "nearest_anchor_distance_mm":float(d.min()),"matched_forensic_faces":0,"front_adjacent_luma_step_dn":step}


def experiment_shape():
    case=RUN/"shape/experiment_001"
    before=load(case/"operator_geometry/PRE_SCORE.json")
    score=load(case/"private_operator_score/SCORE.json")
    with np.load(case/"operator_geometry/native/CURRENT_ONLY.npz") as current, np.load(case/"private_operator_score/native_healthy/NATIVE.npz") as healthy:
        d=np.linalg.norm(healthy["world"]-current["world"],axis=1)
        assert np.count_nonzero(d[current["ring"]]>1e-6)==0 and np.count_nonzero(current["ring"])==169
    with np.load(case/"operator_geometry/FROZEN_PROPOSALS.npz") as p:
        assert np.array_equal(p["visible_ring_fit"],p["unmodified"]) and not np.array_equal(p["local_smoothing"],p["unmodified"])
    rows=score["independent_scores"]
    return {"provided_true_location_separately":True,"undamaged_ring_points":169,"sector_p90_mm":before["ring_fit"]["abs_held_sector_error_p90_mm"],
            "center_range_mm":before["ring_fit"]["center_prediction_interval_mm"],
            "interior_rms_current_simple_smooth_mm":[rows[v]["integrated_depth"]["affected_faces_without_nomination_corners"]["depth_rms_mm"] for v in ("unmodified","local_smoothing")],
            "same_ring_possible_center_separation_mm":before["ambiguity"]["analytic_center_separation_mm"]}


def model(slot):
    r=RUN/"consumer/app_formal_001"/slot
    turn=load(r/"turn_1/TURN.json")
    final=(r/"turn_1/FINAL.txt").read_text(encoding="utf8").strip()
    tid=turn["turn_id"]
    images=[]
    calls=[]
    with (r/"app_protocol/RX.jsonl").open(encoding="utf8") as f:
        for line in f:
            msg=json.loads(line); p=msg.get("params",{}); item=p.get("item",{})
            if p.get("turnId")!=tid: continue
            if msg.get("method")=="item/completed" and item.get("type")=="mcpToolCall":
                calls.append(item["id"])
            if msg.get("method")!="rawResponseItem/completed":continue
            if item.get("type")=="message" and item.get("phase")=="final_answer":
                text="".join(x.get("text","") for x in item.get("content",[])).strip()
                assert text==final
            for value in item.get("output",[]) if isinstance(item.get("output"),list) else []:
                if value.get("type")=="input_image":
                    raw=base64.b64decode(value["image_url"].split(",",1)[1],validate=True)
                    with Image.open(io.BytesIO(raw)) as im:
                        im.load()
                    images.append(hashlib.sha256(raw).hexdigest())
    reported=load(RUN/"consumer/app_formal_001/MODEL_EVIDENCE.json")["slots"][slot]
    assert images==[s["sha256"] for s in reported["actual_model_input_image_blocks"]] and len(set(calls))==len(calls)
    delivered={digest(p) for p in (r/"delivery").rglob("*.png")}
    assert set(images)<=delivered
    links=re.findall(r"\]\((D:/[^)]+\.png)\)",final,re.I)
    assert links
    for link in links:
        fp=Path(link).resolve()
        assert fp.is_relative_to((r/"delivery").resolve()) and digest(fp) in images
        with Image.open(fp) as im: im.load()
    return {"actual_model_images":len(images),"actual_tool_completions":len(calls),"openable_png_links":len(links),
            "terminal_s":(turn["final_ns"]-turn["posted_ns"])/1e9,"source_maintained":reported["native_state_exactly_restored"]}


if __name__=="__main__":
    cases={"d01":(None,None),"d02":("d01",None),"d03":("d01","d01"),"d04":("d01","d02"),
           "d05":(None,None),"d06":(None,None),"d07":("d06","d06"),"d08":(None,None),"d09":(None,None),
           "f01":(None,None),"f02":("f01",None),"f03":("f01","f01"),"f04":("f01","f02"),
           "f05":(None,None),"f06":("f01",None),"t01":(None,None),"t02":("t01",None)}
    result={"source":inventory(),"rank":{k:independent_rank(k,*refs) for k,refs in cases.items()},
            "wind":wind(),"shape":experiment_shape(),"model":{k:model(k) for k in ("s01","s02","s03")}}
    (HERE/"REVIEW.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps({k:v for k,v in result.items() if k!="rank"},ensure_ascii=False))
