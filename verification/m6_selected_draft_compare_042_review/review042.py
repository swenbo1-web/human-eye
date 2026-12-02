"""Read only the frozen 042 Git objects, ordinary traffic and native Blender captures."""
from fractions import Fraction
from hashlib import sha1, sha256
from pathlib import Path
import json
import sys
import tarfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_occluded_face_040_review"))
from review040 import check_pin, digest, git, read, section, wire

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-SELECTED-DRAFT-COMPARE-042")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
DELIVERY = "e5ac964ccdffe8e100d273ff2e563157739abafd"
START = "521c8d9f5c6a09fc9bc6ac9b145cdcbb1c141110"
PRODUCTS = {"stock": "51ec9456fa736a6e520dfdedf0bacfa5be3fa341", "candidate": "a1a19f3dda03c720c2b4031c96ce170af23dc59b"}
FOLDER = "verification/m6_plugin_refine_selected_draft_compare_042"
RAW_SHA = "43296573eb9b6a47f9dcf3852327164294effda852d9ba72697e9445f6aa74bb"
DOSES = {"forward": ("subtle","light"), "reverse": ("light","subtle")}


def pins():
    e = json.loads(git("show", f"{DELIVERY}:{FOLDER}/EVIDENCE.json"))
    assert e["parent"] == START and git("rev-parse",DELIVERY+"^").decode().strip() == PRODUCTS["candidate"]
    assert git("rev-parse",PRODUCTS["candidate"]+"^").decode().strip() == START
    assert git("rev-parse",e["contract"]).decode().strip() == read(ROOT/"intake/FROZEN.json")["contract_blob"] == "9570d39f0844d129599b2465e6241ecc27fa9d8c"
    for file in e["source_files"]:
        assert check_pin(file).read_bytes() == git("show",f"{DELIVERY}:{FOLDER}/{file['relative']}")
    index = check_pin(e["inventory"])
    assert digest(index) == RAW_SHA
    manifest, seen = read(index), set()
    for file in manifest["files"]:
        path = check_pin(file).resolve()
        assert path == (ROOT/file["relative"]).resolve() and path.is_relative_to(ROOT.resolve()) and path not in seen
        seen.add(path)
    assert len(seen) == manifest["entries"] == 1535
    assert sum(file["bytes"] for file in manifest["files"]) == manifest["file_bytes"] == 954226488
    for file in e["primary_evidence"].values():
        assert check_pin(file).resolve() in seen
    identities = {}
    for arm, commit in PRODUCTS.items():
        meta = read(ROOT/arm/"PRODUCT.json")
        assert meta["commit"] == meta["product"]["commit"] == commit
        identity = meta["product"]["identity"]
        tree = {}
        for row in git("ls-tree","-rz",commit).split(b"\0"):
            if row:
                pre,name = row.split(b"\t",1)
                tree[name.decode()] = pre.split()[-1].decode()
        with tarfile.open(check_pin(meta["archive"])) as archive:
            for file in identity["source_files"]:
                name = file["path"]
                data = archive.extractfile(name).read()
                assert data == (ROOT/arm/"src"/name).read_bytes() and sha256(data).hexdigest() == file["sha256"]
                assert sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest() == tree[name]
        identities[arm] = {"source":identity["source_sha256"], "files":len(identity["source_files"])}
    return {"raw_sha256":RAW_SHA,"files":len(seen),"bytes":manifest["file_bytes"],"identities":identities}


def qa(leaf, name):
    packet = read(leaf / (name+".json"))
    assert packet["response"]["status"] == "success" and packet["response"]["result"]["executed"]
    tag, payload = packet["response"]["result"]["result"].strip().split("=",1)
    assert tag == "QA021"
    return json.loads(payload)


def fixture(dose):
    return PRIOR/"engineering/candidate_001"/f"wind_open_{dose}"


def event(rows, op, status):
    return [row for row in rows if row[0] == op and row[2].get("status") == status]


def native(leaf, doses, trials):
    reg = read(leaf/"LIVE_PROFILE_039.json")["local_refine"]["registration"]
    hard = set().union(*reg["hard_regions"].values())
    writable = set(reg["transition_vertices"])
    pinned = [27778,27779,27781,27789,27792,27793,27796,27797,27815]
    ids = reg["source_vertices"]
    weights = [Fraction(x) for x in reg["barycentric"]]
    def center(world):
        return [sum(w*Fraction(n) for w,n in zip(weights, col))/sum(weights) for col in world[ids].T]
    with np.load(leaf/"NATIVE_BEFORE.npz") as before:
        base = before["local"]
        world = before["world"]
        faces = before["triangles"]
        matrix = before["matrix"]
    prior_index = read(HERE.parent/"m6_visible_support_041_review/RESULTS.json")["wind"]
    def cuts(points, material):
        values = {}
        for divisor in (4,2):
            radius = Fraction(str(reg["max_radius_m"]))/divisor
            result = section(points, faces, material, center(world), 1, radius, reg["source_triangle"], writable, hard)
            assert result["status"] == "sampled_subject_surface"
            values["horizontal_radius_div_"+str(divisor)] = result["offset_from_endpoint_line_mm"]
        return values
    states = []
    for idx,(name, dose, trial) in enumerate(zip(("FIRST","SECOND"), doses, trials)):
        with np.load(leaf/f"NATIVE_{name}.npz") as live, np.load(fixture(dose)/"cold_scene/NATIVE.npz") as restored:
            assert all(np.array_equal(live[k],restored[k]) for k in ("local","world","matrix","triangles"))
            assert np.array_equal(faces,live["triangles"]) and np.array_equal(matrix,live["matrix"])
            assert np.array_equal(restored["native_base"],base) and np.array_equal(restored["shape_key_1"], live["local"])
            assert np.array_equal(live["world"],live["local"].astype(float)@matrix[:3,:3].T+matrix[:3,3])
            moved = set(np.flatnonzero((base!=live["local"]).any(axis=1)))
            assert len(moved) == 57 and moved <= writable and not moved.intersection(hard | set(pinned))
            assert np.isin(faces,list(moved)).any(axis=1).sum() == 132
            origin = qa(leaf,"NATIVE_BEFORE")
            probe = qa(leaf,name+"_NATIVE_PROBE")
            assert origin["keys"] == [] and origin["evaluated"] == probe["base"] == sha256(base.tobytes()).hexdigest()
            actual = sha256(live["local"].tobytes()).hexdigest()
            assert probe["evaluated"] == actual and probe["keys"][-1] == ["Human Eye · Local Lift",1.0,actual]
            assert read(fixture(dose)/"INDEPENDENT_REOPEN.json")["result"]["verified"]
            assert read(fixture(dose)/"cold_scene/NATIVE_REOPEN.json")["input"]["sha256"] == prior_index[dose]["saved_sha"]
            if idx == 0:
                states.append({"center":0.0,"sag":cuts(world,restored["material_slots"]), "digest":trial["base_geometry_sha256"],"ref":None})
            offset = np.array([float(y-x) for x,y in zip(center(world),center(live["world"]))])
            outward = np.array(reg["view_direction_outward"],dtype=float)
            states.append({"center":float(1000*reg["units_m"]*(offset@outward)/np.linalg.norm(outward)),
                           "sag":cuts(live["world"],restored["material_slots"]),
                           "digest":trial["evaluated_geometry_sha256"],"ref":trial["preview_ref"]})
    assert qa(leaf,"FIRST_EXACT_AFTER_REVERT") == qa(leaf,"FIRST_NATIVE_PROBE")
    assert qa(leaf,"AFTER_REPEATED_READS") == qa(leaf,"SECOND_NATIVE_PROBE")
    return states


def measure(body, states, step, enhanced):
    original, prior, active = states[0], states[step-1], states[step]
    old = body["local_profile"]
    assert old["binding"]["before_preview_ref"] is None and old["binding"]["before_geometry_sha256"] == original["digest"]
    assert old["binding"]["preview_ref"] == active["ref"] and old["reference_target_depth_mm"] is None
    for key, sag in active["sag"].items():
        row = old["sections"][key]
        assert abs(row["before"]["center_sag_mm"]-original["sag"][key]) < 1e-9
        assert abs(row["after"]["center_sag_mm"]-sag) < 1e-9
    if not enhanced:
        assert "draft_comparison" not in body
        return
    c = body["draft_comparison"]
    assert c["healthy_depth_mm"] is None and c["writes"] == 0 and c["section_comparison_uncertainty_mm"] == .008
    assert c["visibility"]["status"] == "clear" and c["binding"]["source_triangle"] == 50570
    assert c["binding"]["frame"] == [0,0.0] and c["binding"]["scope_ref"] == old["binding"]["scope_ref"]
    for label, state in (("original",original),("previous",prior),("current",active)):
        endpoint = c["binding"][label]
        assert endpoint["preview_ref"] == state["ref"] and endpoint["evaluated_geometry_sha256"] == state["digest"]
    for label, state in (("relative_to_original",original),("relative_to_previous",prior)):
        displacement = active["center"]-state["center"]
        result = c["center"][label]
        assert abs(result["outward_mm"]-displacement) < 1e-7
        assert result["direction"] == ("outward" if displacement > 0 else "inward")
        for key,sag in active["sag"].items():
            delta = state["sag"][key]-sag
            row = c["sections"][key][label]
            assert abs(row["center_sag_decrease_mm"]-delta) < 1e-9
            assert row["shape_change"] == ("shallower_at_center" if delta>0 else "deeper_at_center")
            assert c["sections"][key.replace("horizontal","vertical")][label]["status"] == "unknown"


def check_photos(views, states, doses, reviews, trials, enhanced):
    digests = []
    for view,idx in zip(views,(1,2,2,1),strict=True):
        body, pngs = view[2],view[4]
        assert len(pngs) == 6
        images = sorted(body["images"],key=lambda im:im["content_index"])
        expected = fixture(doses[idx-1])/"official_png"
        for im,sha in zip(images,pngs,strict=True):
            assert digest(expected/(im["role"]+".png")) == sha
            state = states[0 if im["state"] == "before" else idx]
            assert im["evaluated_geometry_sha256"] == state["digest"]
        if enhanced:
            basis=body["comparison_image_basis"]
            assert basis["before"]["evaluated_geometry_sha256"] == states[0]["digest"]
            assert basis["preview"]["preview_ref"] == states[idx]["ref"]
        digests.append({im["role"]:sha for im,sha in zip(images,pngs)})
    assert digests[2] == digests[1] and digests[-1] == digests[0]
    if enhanced:
        for trial in trials:
            assert all(row["status"] == "unknown" for row in trial["draft_comparison"]["images"]["already_published_previous_to_current"].values())
        for review in reviews[1:3]:
            pairs = review["draft_comparison"]["images"]["already_published_previous_to_current"]
            assert pairs["closeup_preview"]["status"] == "unknown"
            for role in ("target_angle_preview","portrait_preview"):
                assert pairs[role]["status"] == "paired"
                for i,k in enumerate(("previous","current")):
                    v = next(im for im in views[i][2]["images"] if im["role"] == role)
                    rc = pairs[role][k]
                    assert rc["sha256"] == digests[i][role] and rc["preview_ref"] == states[i+1]["ref"]
                    assert rc["evaluated_geometry_sha256"] == states[i+1]["digest"]
                    assert rc["camera_sha256"] == sha256(json.dumps(v["camera"],sort_keys=True).encode("utf-8")).hexdigest()
                    assert rc["appearance_sha256"] == views[i][2]["render_appearance_sha256"]
    return sum(len(group) for group in digests)


def changed_pixels(leaf, views):
    counts = {}
    for role in ("front_preview","target_angle_preview","portrait_preview"):
        pictures = []
        for label, event_row in zip(("FIRST","SECOND"),views[:2]):
            path = leaf/(label+"_COMPLETE_VIEW_PNG")/(role+".png")
            image_row = next(row for row in event_row[2]["images"] if row["role"] == role)
            assert digest(path) == event_row[4][image_row["content_index"]-1] == image_row["sha256"]
            with Image.open(path) as im:
                assert im.size == (image_row["width"],image_row["height"])
                pictures.append(np.array(im.convert("RGB"),dtype=np.int16))
        delta = np.max(np.abs(pictures[1]-pictures[0]),axis=2)
        y,x = np.where(delta >= 4)
        counts[role] = {"pixels":int(delta.size),"max_channel_difference":int(delta.max()),
                        "at_least_4_of_255":int(len(x)), "different":int(np.count_nonzero(delta)),
                        "bounding_box":([int(x.min()),int(y.min()),int(x.max()),int(y.max())] if len(x) else None)}
    return counts


def lane(arm,name,identity):
    leaf=ROOT/"engineering"/(arm+"_001")/name
    rows=wire(leaf,identity)
    assert not list((leaf/"delivery").glob("*.blend"))
    result={"calls":len(rows),"wall_s":read(leaf/"CASE.json")["wall_ns"]/1e9,
            "wire_rx_bytes":(leaf/"production/RX.jsonl").stat().st_size,
            "wire_tx_bytes":(leaf/"production/TX.jsonl").stat().st_size}
    if name == "occlusion":
        refusal = rows[-1][2]
        assert refusal["reason"] == "visible_support_independent_foreground" and not refusal["wrote_shape_key"]
        assert qa(leaf,"NATIVE_BEFORE") == qa(leaf,"FOREGROUND_UNCHANGED")
        return result
    if name == "external":
        assert rows[-1][3] and not rows[-1][2]["host_mutation_started"] and "external_edit" in rows[-1][2]["error"]
        assert qa(leaf,"EXTERNAL_REFUSE_PRESERVES_SELECTED") == qa(leaf,"FIRST_NATIVE_PROBE")
        return result
    enhanced = arm == "candidate"
    attempts, plan = event(rows,"preview","previewed"),event(rows,"plan_visible_lift","visible_lift_plan")
    assert len(rows) == 17 and len(attempts) == len(plan) == 2
    for i,row in enumerate(attempts):
        assert row[1] == plan[i][2]["next_actions"]["preview_visible_only"]["arguments"]
        assert row[1]["strength"] == DOSES[name][i]
    trials=[r[2] for r in attempts]
    states=native(leaf,DOSES[name],trials)
    reviews=[r[2] for r in event(rows,"review","reviewed")]
    live_scope=event(rows,"bind","bound")[0][2]["scope_ref"]
    for body,step in zip(trials + reviews, (1,2,1,2,2,1), strict=True):
        assert body["local_profile"]["binding"]["scope_ref"] == live_scope
        measure(body,states,step,enhanced)
    for body in reviews:
        checks=body["checks"]
        guards=checks["contact_and_face_orientation"]
        assert checks["outside_support_changes"] == 0 and not any(checks["hard_position_changes"].values())
        assert guards["status"] == "pass" and guards["contacts"]["completed"] and guards["flips"]["checked"]==132
        assert not any(guards["contacts"][k] for k in ("new_penetration_count","new_boundary_touch_count","unknown_pair_count"))
        assert guards["flips"]["fail_count"] == guards["flips"]["unknown_count"] == 0
    rejected=event(rows,"review","error")
    assert len(rejected)==2 and [x[1]["preview_ref"] for x in rejected] == [states[1]["ref"],states[2]["ref"]]
    assert all(r[3] and not r[2]["host_mutation_started"] for r in rejected)
    undo=event(rows,"revert","reverted")[0][2]
    assert undo["selected_draft_restored_exactly"] and undo["restored_selected_preview_ref"] == states[1]["ref"]
    views=event(rows,"view_preview","preview_view")
    result["png_blocks"]=check_photos(views,states,DOSES[name],reviews,trials,enhanced)
    result["first_and_second_actual_image_difference"]=changed_pixels(leaf,views)
    result["renders"]=[[v[2]["work"][k] for k in ("baseline_renders_this_request","preview_renders_this_request")] for v in views]
    assert result["renders"][2:] == [[0,0],[0,0]]
    result["delta_mm"]={}
    for k,state in (("previous",states[1]),("original",states[0])):
        result["delta_mm"][k]={"center_outward":states[2]["center"]-state["center"],
            "shallower_at_7mm":state["sag"]["horizontal_radius_div_2"]-states[2]["sag"]["horizontal_radius_div_2"],
            "shallower_at_3_5mm":state["sag"]["horizontal_radius_div_4"]-states[2]["sag"]["horizontal_radius_div_4"]}
    result["utf8_second_preview_review"]=[len(x.encode("utf-8")) for x in
        (json.loads(raw)["result"]["content"][0]["text"] for i,raw in enumerate((leaf/"production/RX.jsonl").read_bytes().splitlines()) if i in (8,10))]
    return result


def main():
    provenance=pins()
    result={arm:{n:lane(arm,n,pin["source"]) for n in (*DOSES,"external","occlusion")}
            for arm,pin in provenance["identities"].items()}
    for k in DOSES:
        a,b = (result[arm][k] for arm in ("stock","candidate"))
        assert a["delta_mm"] == b["delta_mm"] and a["renders"] == b["renders"]
        assert a["first_and_second_actual_image_difference"] == b["first_and_second_actual_image_difference"]
        assert [y-x for x,y in zip(a["utf8_second_preview_review"],b["utf8_second_preview_review"])] == [3735,5553]
    out=HERE/"RESULTS.json"
    out.write_text(json.dumps({"provenance":provenance,"ordinary":result},ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(out, digest(out))


if __name__ == "__main__":
    main()
