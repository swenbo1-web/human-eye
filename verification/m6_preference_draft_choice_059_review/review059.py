"""Recompute the two Fengchi draft choices from the 059 Blender captures and desktop traffic."""
import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"m6_section_crest_058_review"))
import review058 as prior

wire, geometry, read = prior.wire, prior.geometry, prior.read
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PREFERENCE-DRAFT-CHOICE-059")
BASE = prior.PRODUCT
PRODUCT = "1e0ecce5604be8af1b61c3426a8c66f1be8a370a"
DELIVERY = "94616c66515020a1cae00e46869bb7e9c76ef7c2"
PIN = "e5c9c4cef2df4ffb8686fbb027221479c202688d9289adbbdbe7fdf1e3d6d45c"
SAVE = {"light": "48ace74abc9a7ef09a8c9014755f116806686ad74baf2a96695b425b31b4b5f8",
        "balanced": "4ff33d440fd49d3987bb9a38663b7a8a1d814d35c31b6c6cf5b327091a53266c"}
TASK = HERE.parents[1]/"docs/M6_PLUGIN_REFINE_PREFERENCE_DRAFT_CHOICE_059_TASK.md"


def pins():
    manifest = ROOT/"RAW_INVENTORY.json"
    assert wire.digest(manifest) == PIN
    data = read(manifest)
    assert len(data["files"]) == len({r["relative"] for r in data["files"]}) == 1020
    for row in data["files"]:
        path = (ROOT/row["relative"]).resolve()
        assert path.is_relative_to(ROOT.resolve()) and path == Path(row["path"]).resolve()
        assert path.stat().st_size == row["bytes"] and wire.digest(path) == row["sha256"], path
    assert sum(r["bytes"] for r in data["files"]) == data["file_bytes"] == 421807569
    product = read(ROOT/"candidate_B/PRODUCT.json")["product"]
    assert product["commit"] == PRODUCT
    src = ROOT/"candidate_B/src"
    identities = {p["path"]:p["sha256"] for p in product["identity"]["source_files"]}
    assert identities == {p.relative_to(src).as_posix():wire.digest(p) for p in src.rglob("*.py")}
    objects = {}
    tree = subprocess.check_output(["git","ls-tree","--full-tree","-rz",PRODUCT],cwd=HERE)
    for row in tree.rstrip(b"\0").split(b"\0"):
        meta, name = row.split(b"\t",1)
        objects[name.decode()] = meta.split()[-1].decode()
    for name in [*identities,"pyproject.toml"]:
        contents = (src/name).read_bytes()
        assert hashlib.sha1(b"blob "+str(len(contents)).encode()+b"\0"+contents).hexdigest() == objects[name]
    assert len(identities)+1 == product["module_count"] == 175
    return {"files":len(data["files"]), "bytes":data["file_bytes"], "manifest_sha256":PIN,
            "git_source_files":product["module_count"], "source_sha256":product["identity"]["source_sha256"]}


def ordinary(leaf, product):
    prior.previous.custody(leaf,product)
    tx, frames = wire.app(leaf)
    assert not any(q["method"] == "turn/start" for q in tx)
    requests = [q for q in tx if q["method"] == "mcpServer/tool/call"]
    replies = {f["id"]:f["result"] for _,f in frames if "result" in f}
    streams = [p.parent for p in (leaf/"service_wire").glob("*/ROUTE.jsonl") if p.stat().st_size]
    owner, = streams
    backend = [json.loads(line) for line in (owner/"IN.jsonl").read_bytes().splitlines()]
    outputs = {v["id"]:v["result"] for line in (owner/"OUT.jsonl").read_bytes().splitlines()
               if "result" in (v:=json.loads(line)) and "id" in v}
    calls = [c for c in backend if c.get("method") == "tools/call"]
    result = []
    for q, c in zip(requests,calls,strict=True):
        assert c["params"]["arguments"] == q["params"]["arguments"]
        text = replies[q["id"]]["content"][0]["text"]
        assert text == outputs[c["id"]]["content"][0]["text"]
        result.append((c["params"]["arguments"],json.loads(text),len(text.encode("utf-8"))))
    return result


def stages(leaf, pair, names):
    binding = pair["binding"]
    config = read(leaf/"REVIEW_SERVICE.json")["local_refine"]
    dossier = read(leaf/"OPPOSITE_EYE_DOSSIER.json")
    assert binding["session_id"] == config["session_id"] and binding["registration_sha256"] == wire.digest(leaf/"OPPOSITE_EYE_DOSSIER.json")
    _, centers, _, _ = geometry.registration()
    section = pair["section_comparison"]
    assert section["status"] == "measured" and not pair["writes"] and not pair["requests_further_edit"]
    assert pair["source_work"]["current_native_scene_captures"] == 1 and pair["source_work"]["before_native_scene_captures"] == 0
    patch = pair["patch"]
    assert patch["status"] == "unknown" and (patch["common"]["valid"],patch["common"]["total"]) == (251,377)
    result = {}
    for (role,file), name in zip((("before","comparative.blend"),("current","native/input.blend")),names,strict=True):
        npz = leaf/"profile_endpoints"/(role+".npz")
        assert binding[role+"_stage"] == name
        assert binding[role+"_file_sha256"] == wire.digest(leaf/file) == SAVE[name]
        assert binding[role+"_native_sha256"] == wire.digest(npz)
        mesh = geometry.Native(npz,dossier["angle_world"])
        if role == "current":
            with np.load(leaf/"NATIVE_BEFORE.npz") as live:
                np.testing.assert_array_equal(mesh.xyz,live["world"])
        eyes = {}
        for side,sign in (("target",1),("reference",-1)):
            center = centers[side]
            native = prior.previous.half_section_maximum(mesh,center,sign)
            half = section[role][side]["nasal_half_maximum"]
            assert abs(native["height_mm"]-half["outward_above_own_chord_mm"]) < 1e-8
            assert abs(native["toward_temple_mm"]+half["toward_nose_mm"]) < 1e-8
            assert half["location"] == ("interior" if side == "target" else "center_boundary")
            prior.check_source(mesh,center,side,sign,half)
            sag = -mesh.height(center,0,0,sign)
            assert abs(sag-section[role][side]["center_sag_mm"]) < 1e-8
            eyes[side] = {"center_sag_mm":sag,"height_mm":native["height_mm"],
                          "toward_nose_mm":half["toward_nose_mm"],"face":half["source"]["source_triangle"]}
        target, ref = eyes["target"], eyes["reference"]
        result[role] = {"draft":name, "eyes":eyes, "center_gap_mm":target["center_sag_mm"]-ref["center_sag_mm"],
                        "crest_height_gap_mm":abs(target["height_mm"]-ref["height_mm"])}
    change = section["current_minus_before"]
    new, old = result["current"], result["before"]
    for key,delta in (("target_excess_sag_mm",new["center_gap_mm"]-old["center_gap_mm"]),
                      ("nasal_maximum_absolute_gap_mm",new["crest_height_gap_mm"]-old["crest_height_gap_mm"]),
                      ("target_nasal_maximum_height_mm",new["eyes"]["target"]["height_mm"]-old["eyes"]["target"]["height_mm"])):
        assert abs(delta-change[key]) < 1e-8
    return {"stages":result,"change_current_minus_before":change,"common":patch["common"]}


def engineering():
    base = ordinary(ROOT/"preflight/base_001/paired",BASE)
    assert len(base) == 5 and all("section_comparison" not in b.get("bilateral_change",{}) for _,b,_ in base)
    assert base[-1][0]["preview_ref"] == "before" and base[-1][1]["opposite_eye_comparison"]["section"] == {"status":"unknown"}
    c = ROOT/"preflight/candidate_001"
    positive = ordinary(c/"paired",PRODUCT)
    section, default, points, single = [body for _,body,_ in positive]
    pa = section["bilateral_change"]
    assert default["bilateral_change"]["work"] == base[1][1]["bilateral_change"]["work"]
    assert all(p["patch"] == pa["patch"] for p in (default["bilateral_change"],base[1][1]["bilateral_change"]))
    assert positive[1][2] == base[1][2] == 11713
    assert base[0][1]["opposite_eye_comparison"]["section"] == single["opposite_eye_comparison"]["section"]
    assert base[2][1]["bilateral_change"]["point_detail"] == points["bilateral_change"]["point_detail"]
    point_control = prior.previous.grid(c/"paired",points)
    forward = stages(c/"paired",pa,("light","balanced"))
    reverse = stages(c/"reversed",ordinary(c/"reversed",PRODUCT)[0][1]["bilateral_change"],("balanced","light"))
    same_row = ordinary(c/"same",PRODUCT)[0][1]["bilateral_change"]
    same_name = same_row["binding"]["current_stage"]
    equal = stages(c/"same",same_row,(same_name,same_name))
    assert forward["stages"]["before"] == reverse["stages"]["current"] and forward["stages"]["current"] == reverse["stages"]["before"]
    assert all(v == 0 for v in equal["change_current_minus_before"].values())
    refusal = ordinary(c/"foreground",PRODUCT)[0][1]
    assert refusal["status"] == "unknown" and "section_comparison" not in refusal["bilateral_change"]
    reg = read(c/"paired/REVIEW_SERVICE.json")["local_refine"]["registration"]
    cut = read(ROOT.parent/"M6-PLUGIN-REFINE-OPPOSITE-EYE-048/INPUTS.json")["reference_side_motion_only_world_y_cut"]
    with np.load(c/"paired/profile_endpoints/before.npz") as a,np.load(c/"paired/profile_endpoints/current.npz") as b:
        for field in ("triangles","polygons","triangle_loops","material_slots","matrix","native_base","shape_key_0"):
            np.testing.assert_array_equal(a[field],b[field])
        changed = set(np.flatnonzero(np.any(a["world"] != b["world"],axis=1)))
        hard = set().union(*reg["hard_regions"].values())
        opposite = set(np.flatnonzero(a["world"][:,1] <= cut))
        assert len(changed) == 22 and changed <= set(reg["transition_vertices"])
        assert not changed & (hard|opposite) and len(opposite) == 12882
    photos = ordinary(c/"photo_regression",PRODUCT)[0][1]["originals_delivery"]["files"]
    assert {f["role"] for f in photos} == set(prior.previous.prior.WANTED)
    for file in photos:
        p = Path(file["path"])
        os_read = read(ROOT/"audit/photo_059_after_owner_exit"/(file["role"]+"_OPEN.json"))["actual_win_native_decoding"]
        assert wire.digest(p) == file["sha256"] == os_read["sha256"] and not os_read["administrator_token"]
        with Image.open(p) as image:
            assert image.size == prior.previous.prior.WANTED[file["role"]]
            assert hashlib.sha256(image.convert("RGB").tobytes()).hexdigest() == os_read["rgb_sha256"]
    assert "Ran 41 tests" in (ROOT/"audit/PRODUCT_TESTS_001.txt").read_text("utf-8")
    return {"actual_unsupplemented_calls":len(base), "forward":forward,"reverse":reverse,"same":equal,
            "foreground":refusal["bilateral_change"]["reason"],"ordinary_point_regression":point_control,
            "different_saved_vertices":len(changed),"reference_side_intact_vertices":len(opposite),
            "paired_default_bytes":positive[1][2],"paired_sections_bytes":positive[0][2],"section_work":pa["section_comparison"]["work"],
            "paired_total_work":pa["work"],"default_work":default["bilateral_change"]["work"],"originals_opened":len(photos)}


def session(slot, index, expected):
    leaf = ROOT/"formal/formal_001"/slot
    run = prior.previous.custody(leaf,PRODUCT)
    conf = read(leaf/"EFFECTIVE_READONLY.json")
    assert (conf["model"],conf["reasoning_effort"],conf["sandbox"]) == ("gpt-5.6-sol","medium","read-only")
    assert len(read(leaf/"VISIBLE_CATALOG.json")["human_eye"]) == 7
    tx, frames = wire.app(leaf)
    q, = [e["params"] for e in tx if e.get("method") == "turn/start"]
    prompts = [s[2:] for s in TASK.read_text("utf-8").splitlines() if s.startswith("> ")]
    assert q["input"][0]["text"] == prompts[index] and not any(e.get("method") == "turn/interrupt" for e in tx)
    turn = read(leaf/"turn_1/TURN.json")
    calls, cap = wire.business(leaf,q["threadId"],turn["turn_id"])
    assert len(calls) == 2 and cap == 12 and all(c["ledger"]["wire_returned_ns"] for c in calls)
    view, detail = calls
    assert view["args"]["op"] == "view_preview" and detail["args"]["measurement_detail"] == "sections"
    catalog = read(leaf/"VISIBLE_CATALOG.json")["human_eye"]
    reference = catalog["human_eye_local_refine"]["inputSchema"]["properties"]["reference_ref"]["const"]
    assert reference == detail["args"]["reference_ref"] == detail["body"]["bilateral_change"]["binding"]["reference_ref"]
    measured = stages(leaf,detail["body"]["bilateral_change"],("light","balanced"))
    assert measured == expected
    results, groups, starts, fragments = {},{},{},defaultdict(str)
    visible, images = [], []
    final_at = state = usage = None
    answer = (leaf/"turn_1/FINAL.txt").read_text("utf-8").strip()
    for stamp, frame in frames:
        p, kind = frame.get("params",{}), frame.get("method")
        if p.get("threadId") != q["threadId"]:
            continue
        if kind == "turn/completed" and p["turn"]["id"] == turn["turn_id"]:
            state = p["turn"]["status"]
        if p.get("turnId") != turn["turn_id"]:
            continue
        item = p.get("item",{})
        if kind == "item/started" and item.get("type") == "mcpToolCall" and item["server"] == "human_eye":
            starts[item["id"]] = stamp
        if kind == "rawResponseItem/completed" and item.get("type") == "custom_tool_call":
            groups[item["id"]] = item["call_id"]
        if kind == "rawResponseItem/completed" and item.get("type") == "custom_tool_call_output":
            output = item["output"]
            results[item["call_id"]] = (stamp,output)
            if isinstance(output,list):
                images.extend(wire.png_key(z["image_url"].split(",",1)[1]) for z in output if z["type"] == "input_image")
        if kind == "item/agentMessage/delta":
            fragments[p["itemId"]] += p["delta"]
            visible.append((stamp,p["itemId"],fragments[p["itemId"]]))
        if kind == "item/completed" and item.get("phase") == "final_answer":
            assert fragments[item["id"]] == item["text"] == answer
            final_at = stamp
        if kind == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert state == "completed" and len(images) == 4 and set(starts) == {c["id"] for c in calls}
    assert Counter(images) == Counter(view["pngs"]) and not detail["pngs"]
    intake, outputs = results[groups[detail["group"]]]
    full, = [v["text"] for v in outputs if prior.previous.prior.contains_result(v.get("text",""),detail["body"])]
    assert len(full.encode("utf-8")) == 17816 and detail["ledger"]["wire_returned_ns"] <= intake
    seal = read(ROOT/("audit/"+slot+"_ASSOCIATED_001.json"))["sealed_quote"]
    assert wire.digest(Path(seal["path"])) == seal["sha256"]
    marks = read(Path(seal["path"]))["independent_claims"]
    needed = ["centers","two_heights","recommendation","limits"]
    if index:
        needed.append("reference_height_or_gaps")
    instants = {k:next(t for t,i,txt in visible if i == marks[k]["item"] and marks[k]["whole_phrase_first_seen"] in txt) for k in needed}
    assert all(intake < v <= final_at for v in instants.values())
    for token in ("0.0573","0.3074","0.2563","0.1407","251/377"):
        assert token in answer
    assert ("当前稿（balanced）" if not index else "保留对照稿") in answer.splitlines()[0]
    assert ("0.1156" if not index else "0.0061") in answer and "0.1095" in answer
    if index:
        assert "0.2502" in answer
    def seconds(t):
        return round((t-turn["posted_ns"])/1e9,6)
    return {"thread":q["threadId"],"call_count":len(calls),"choice":"light" if index else "balanced",
            "full_body_bytes":len(full.encode("utf-8")),"pngs":len(images),"first_call_s":seconds(starts[view["id"]]),
            "both_stages_in_model_s":seconds(intake),"visible_choice_s":seconds(instants["recommendation"]),
            "complete_s":seconds(max(instants.values())),"final_s":seconds(final_at),"window_s":run["wall_ns"]/1e9,
            "usage":usage}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    checked = pins()
    proof = engineering()
    formal = ROOT/"formal/formal_001"
    assert read(formal/"s01/PUBLIC_CONTEXT.json") == read(formal/"s02/PUBLIC_CONTEXT.json")
    catalogs = []
    for role in ("s01","s02"):
        catalog = read(formal/role/"VISIBLE_CATALOG.json")["human_eye"]
        catalog["human_eye_local_refine"]["inputSchema"]["properties"]["reference_ref"]["const"] = "<this saved pair>"
        catalogs.append(catalog)
    assert catalogs[0] == catalogs[1]
    runs = [session(slot,i,proof["forward"]) for i,slot in enumerate(("s01","s02"))]
    assert runs[0]["thread"] != runs[1]["thread"]
    result = {"delivery":DELIVERY,"product":PRODUCT,"inventory":checked,"engineering":proof,"formal":runs}
    output = json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+"\n"
    if args.output:
        args.output.write_bytes(output.encode("utf-8"))
    else:
        print(output,end="")
