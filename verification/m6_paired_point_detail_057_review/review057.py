"""Verify the ordinary 057 calls, native point values and the two independent model answers."""
import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "m6_paired_review_entry_055_review"))
import review055 as prior

wire, geometry, read = prior.wire, prior.geometry, prior.read
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-PAIRED-POINT-DETAIL-057")
BASE = "d97baaebf2398c9a0d1c40da42271f50a811ce0e"
PRODUCT = "1ea56fdb1f6eb4be3fe18ec086cecca577aa9e78"
PIN = "b461e081133e8d89647c36f7eda998f24f870cc537c5e603f555b36d0bf6b940"
HERE = Path(__file__).resolve().parent


def inventory():
    path = ROOT/"RAW_INVENTORY.json"
    assert wire.digest(path) == PIN
    rows = read(path)["files"]
    assert len(rows) == len({x["relative"] for x in rows}) == 1500
    for row in rows:
        f = (ROOT/row["relative"]).resolve()
        assert f.is_relative_to(ROOT.resolve()) and f == Path(row["path"]).resolve()
        assert f.stat().st_size == row["bytes"] and wire.digest(f) == row["sha256"], f
    size = sum(r["bytes"] for r in rows)
    assert size == read(path)["file_bytes"] == 640329915
    return {"files":len(rows),"bytes":size,"sha256":PIN}


def custody(leaf, product):
    r = read(leaf/"RESULT.json")
    assert r["product"]["commit"] == product and r["native_unchanged"]
    wire.same_native_bytes(leaf/"NATIVE_BEFORE.npz",leaf/"NATIVE_AFTER.npz")
    b,a = [read(leaf/f"READBACK_{s}.json") for s in ("BEFORE","AFTER")]
    assert a["scope"] == b["scope"] and a["probe"] == b["probe"]
    close, owner = r["app_close"],read(leaf/"OWNER_EXIT.json")
    assert not close["pids"] and not close["forced"] and close["readers_joined"] and close["exit_code"] == 0
    assert owner["process_reaped"] and owner["exit_code"] == 0 and not owner["released_port"]["any_listener"]
    assert all(v["pids_absent"] for v in r["relay_shutdown"].values())
    return r


def direct(batch,case):
    leaf = ROOT/"preflight"/batch/case
    custody(leaf,BASE if batch == "base_001" else PRODUCT)
    tx, frames = wire.app(leaf)
    assert not any(q["method"] == "turn/start" for q in tx)
    out = {e["id"]:e["result"] for _,e in frames if "result" in e}
    result = []
    for q in tx:
        if q.get("method") == "mcpServer/tool/call":
            text = out[q["id"]]["content"][0]["text"]
            result.append((q["params"]["arguments"],json.loads(text),len(text.encode("utf-8"))))
    return result


def grid(leaf,body):
    pair = body["bilateral_change"]
    points = pair["point_detail"]
    u,v = points["toward_temple_mm"],points["up_mm"]
    np.testing.assert_array_equal(u,np.arange(-3.5,3.51,.25))
    np.testing.assert_array_equal(v,np.arange(-1.5,1.51,.25))
    mask, centers, _, _ = geometry.registration()
    reg = read(geometry.REG/"registration/BASE_POINTS.json")
    visible = np.logical_and(*[np.array([[p["status"] == "measured" for p in row] for row in reg[side]])
                               for side in ("target","reference")])
    axes = read(leaf/"OPPOSITE_EYE_DOSSIER.json")["angle_world"]
    meshes = []
    for stage, name in (("before","comparative.blend"),("current","native/input.blend")):
        npz = leaf/"profile_endpoints"/(stage+".npz")
        assert wire.digest(npz) == pair["binding"][stage+"_native_sha256"]
        assert wire.digest(leaf/name) == pair["binding"][stage+"_file_sha256"]
        meshes.append(geometry.Native(npz,axes))
    counts = Counter()
    errors, selected = [], {}
    for i, row in enumerate(points["rows"]):
        assert len(row) == len(u)
        for j, value in enumerate(row):
            if not mask[i,j]:
                assert value == ("E" if visible[i,j] else "V")
                counts[value] += 1
                continue
            assert isinstance(value,(int,float)) and np.isfinite(value)
            refs = [m.height(centers["reference"],u[j],v[i],-1) for m in meshes]
            target = [m.height(centers["target"],u[j],v[i],1) for m in meshes]
            assert abs(refs[0]-refs[1]) < 1e-8
            gaps = [abs(h-r) for h,r in zip(target,refs)]
            independent = gaps[0]-gaps[1]
            errors.append(abs(value-independent))
            counts["closer" if independent > .008 else "farther" if independent < -.008 else "within"] += 1
            if (u[j],v[i]) == (.5,-.5):
                selected = {"before_gap_mm":gaps[0],"current_gap_mm":gaps[1],"nominal_gain_mm":independent}
    assert len(points["rows"]) == 13 and len(errors) == 251 and counts["V"] == 91 and counts["E"] == 35
    assert max(errors) < 1e-8 and points["rows"][11][16] == "V" and not pair["requests_further_edit"]
    assert [counts[k] for k in ("closer","farther","within")] == [pair["patch"]["nominal"][k]
            for k in ("closer","farther","within_numeric_resolution")]
    return {"counts":dict(counts),"max_native_error_mm":max(errors),"chosen_lower":selected,"chosen_upper":"V"}


def engineering():
    out, rays = {}, {}
    for case,slot,position in (("s01_p05","s01",5),("s02_p01","s02",1),("s03_p01","s03",1)):
        leaf = prior.ROOT/"formal/formal_001"/slot
        old,_ = wire.business(leaf,read(leaf/"THREAD_START.json")["thread"]["id"],read(leaf/"turn_1/TURN.json")["turn_id"])
        original = old[position-1]["args"]
        a,b = [direct(batch,case) for batch in ("base_001","candidate_001")]
        cleaned = lambda args: {k:v for k,v in args.items() if k not in ("reference_ref","session_id")}
        assert cleaned(a[0][0]) == cleaned(b[0][0]) == cleaned(original)
        assert a[0][1]["error"] == "local_refine_operation_arguments_invalid"
        for rows in (a,b):
            assert rows[0][0] == {**rows[1][0],"measurement_detail":"points"}
        pair = b[0][1]["bilateral_change"]
        summary,base_summary = b[1][1]["bilateral_change"],a[1][1]["bilateral_change"]
        for c in (pair,summary,base_summary):
            assert c["work"] == pair["work"] and c["patch"] == pair["patch"]
            assert c["source_work"]["current_native_scene_captures"] == 1 and c["source_work"]["before_native_scene_captures"] == 0
        assert "point_detail" not in summary and "point_detail" not in base_summary
        out[case] = grid(ROOT/"preflight/candidate_001"/case,b[0][1])
        rays[case] = {"work":pair["work"],"extra_app_text_bytes":b[0][2]-b[1][2],
                      "format_ms":pair["point_detail_format_wall_ns"]/1e6}
    same, = direct("candidate_001","same")
    same_rows = same[1]["bilateral_change"]["point_detail"]["rows"]
    assert Counter(x for row in same_rows for x in row) == {0:251,"V":91,"E":35}
    refused = direct("candidate_001","foreground") + direct("candidate_001","foreign")
    assert all(b["status"] == "unknown" and "point_detail" not in b["bilateral_change"] for _,b,_ in refused)
    assert all(b["error"] == "local_refine_operation_arguments_invalid" for _,b,_ in direct("candidate_001","invalid"))
    assert direct("candidate_001","s03_p01")[-1][1]["status"] == "target_depth_unknown"
    photo, = direct("candidate_001","photo_regression")
    files = photo[1]["originals_delivery"]["files"]
    assert {f["role"] for f in files} == set(prior.WANTED)
    for f in files:
        path = Path(f["path"])
        opened = read(ROOT/"audit/photo_reopen_001"/(f["role"]+"_OPEN.json"))["actual_win_native_decoding"]
        assert wire.digest(path) == f["sha256"] == opened["sha256"]
        with Image.open(path) as image:
            assert image.size == prior.WANTED[f["role"]]
            assert hashlib.sha256(image.convert("RGB").tobytes()).hexdigest() == opened["rgb_sha256"]
    return {"historical":out,"per_request_cost":rays,"actual_refusals":[b["bilateral_change"]["reason"] for _,b,_ in refused]}


def natural(slot,product):
    leaf = ROOT/"formal/formal_001"/slot
    result = custody(leaf,product)
    cfg = read(leaf/"EFFECTIVE_READONLY.json")
    assert (cfg["model"],cfg["reasoning_effort"],cfg["sandbox"]) == ("gpt-5.6-sol","medium","read-only")
    assert len(read(leaf/"VISIBLE_CATALOG.json")["human_eye"]) == 7
    tx,frames = wire.app(leaf)
    user, = [q["params"] for q in tx if q["method"] == "turn/start"]
    prompt, = user["input"]
    contract = (HERE.parents[1]/"docs/M6_PLUGIN_REFINE_PAIRED_POINT_DETAIL_057_TASK.md").read_text("utf-8")
    assert "> "+prompt["text"]+"\n" in contract and not any(q["method"] == "turn/interrupt" for q in tx)
    turn = read(leaf/"turn_1/TURN.json")
    calls,cap = wire.business(leaf,user["threadId"],turn["turn_id"])
    assert cap == 12 and all(c["ledger"]["wire_returned_ns"] for c in calls)
    groups,received,started,ended,fragments,visible = {},{},{},{},defaultdict(str),[]
    pngs, terminal, final_at, usage = [], None, None, None
    final = (leaf/"turn_1/FINAL.txt").read_text("utf-8").strip()
    for at,e in frames:
        p,k = e.get("params",{}),e.get("method")
        if p.get("threadId") != user["threadId"]:
            continue
        if k == "turn/completed" and p["turn"]["id"] == turn["turn_id"]:
            terminal = p["turn"]["status"]
        if p.get("turnId") != turn["turn_id"]:
            continue
        it = p.get("item",{})
        if it.get("type") == "mcpToolCall" and it["server"] == "human_eye":
            if k == "item/started":
                started[it["id"]] = at
            if k == "item/completed":
                ended[it["id"]] = at
        if k == "rawResponseItem/completed" and it.get("type") == "custom_tool_call":
            groups[it["id"]] = it["call_id"]
        if k == "rawResponseItem/completed" and it.get("type") == "custom_tool_call_output":
            received[it["call_id"]] = (at,it["output"])
            if isinstance(it["output"],list):
                pngs.extend(wire.png_key(z["image_url"].split(",",1)[1]) for z in it["output"] if z["type"]=="input_image")
        if k == "item/agentMessage/delta":
            fragments[p["itemId"]] += p["delta"]
            visible.append((at,p["itemId"],fragments[p["itemId"]]))
        if k == "item/completed" and it.get("phase") == "final_answer":
            assert fragments[it["id"]] == it["text"] == final
            final_at = at
        if k == "thread/tokenUsage/updated":
            usage = p["tokenUsage"]["total"]
    assert set(started) == set(ended) == {c["id"] for c in calls} and terminal == "completed" and final_at
    assert Counter(pngs) == Counter(key for c in calls for key in c["pngs"])
    decisive = [c for c in calls if "point_detail" in c["body"].get("bilateral_change",{})]
    enough = complete = size = point = None
    if product == PRODUCT:
        c, = decisive
        assert calls == [c] and not pngs
        enough,output = received[groups[c["group"]]]
        text, = [z["text"] for z in output if prior.contains_result(z.get("text",""),c["body"])]
        size = len(text.encode("utf-8"))
        assert size == 19779 and c["ledger"]["wire_returned_ns"] <= enough
        point = grid(leaf,c["body"])
        marks = read(Path(read(ROOT/"audit/S02_ASSOCIATED_001.json")["sealed_visible_marks"]["path"]))["independent_claims"]
        complete = max(next(t for t,i,s in visible if i == marks[key]["item"] and marks[key]["whole_phrase_first_seen"] in s)
                       for key in ("lower","upper"))
        assert enough < complete <= final_at and "0.41 mm" in final and "共同可见的同层" in final
    else:
        assert len(calls) == 8 and len(pngs) == 4 and not decisive and "0.38 mm" in final
        c = calls[3]
        evidence = c["body"]["opposite_eye_comparison"]
        _,output = received[groups[c["group"]]]
        assert [1.25,0,[]] in evidence["patch"]["paired_valid_rows"]
        assert any("[1.25, 0, []]" in z.get("text","") for z in output)
    def seconds(t):
        return round((t-turn["posted_ns"])/1e9,6) if t else None
    return {"calls":len(calls),"pngs":len(pngs),"first_call_s":seconds(started[calls[0]["id"]]),
            "first_wire_reply_s":seconds(calls[0]["ledger"]["wire_returned_ns"]),
            "full_point_body_in_model_bytes":size,"sufficient_input_s":seconds(enough),"first_complete_s":seconds(complete),
            "final_s":seconds(final_at),"full_window_s":result["wall_ns"]/1e9,"tokens":usage,"paired_points":point}


def half_section_maximum(mesh, center, sign):
    """Maximize front depth minus the full chord on the closed nasal half of the cut.

    On each triangle slice the objective is linear. A global maximum over all slices
    occurs on a triangle edge or at a clipping boundary, also for coplanar triangles.
    """
    y,z = center
    half = .0035
    surface = mesh.views["front"]
    yl,yr = y-half,y+half
    xl,xr = surface.depth(yl,z),surface.depth(yr,z)
    nasal = y-sign*half
    lo,hi = sorted((nasal,y))
    triangles = np.flatnonzero((surface.low[:,2] <= z) & (surface.high[:,2] >= z)
                               & (surface.low[:,1] <= hi) & (surface.high[:,1] >= lo))
    candidates = [(v,surface.depth(v,z)) for v in (y,nasal)]
    for row in triangles:
        tri = surface.tris[row]
        for a,b in zip(tri,np.roll(tri,-1,axis=0)):
            if a[2] == z and lo <= a[1] <= hi:
                candidates.append((a[1],a[0]))
            if min(a[2],b[2]) < z < max(a[2],b[2]):
                p = a+(z-a[2])/(b[2]-a[2])*(b-a)
                if lo <= p[1] <= hi:
                    candidates.append((p[1],p[0]))
    heights = [(1000*(x-xl-(xr-xl)*(v-yl)/(yr-yl)),1000*sign*(v-y)) for v,x in candidates]
    h,u = max(heights)
    return {"height_mm":h,"toward_temple_mm":u}


def reference_crest():
    case = "s03_p01"
    reply = next(b for a,b,_ in direct("candidate_001",case) if "opposite_eye_comparison" in b)
    section = reply["opposite_eye_comparison"]["section"]
    crest = section["reference"]["nasal_crest"]
    leaf = ROOT/"preflight/candidate_001"/case
    mesh = geometry.Native(leaf/"profile_endpoints/current.npz",read(leaf/"OPPOSITE_EYE_DOSSIER.json")["angle_world"])
    _,centers,_,_ = geometry.registration()
    center = centers["reference"]
    face = crest["source"]["source_triangle"]
    triangle = mesh.xyz[mesh.faces[face]]
    assert face == 16734 and mesh.polygons[face] == 11638 and mesh.slots[face] == 0
    rows = []
    for u in (crest["offset_from_center_mm"],-.25,-.125,-.01,0.):
        yz = [center[0]-u/1000,center[1]]
        xyz = np.array([mesh.depth("front",*yz),*yz])
        two = np.linalg.lstsq((triangle[1:]-triangle[0]).T,xyz-triangle[0],rcond=None)[0]
        weights = np.r_[1-two.sum(),two]
        assert weights.min() >= -1e-7 and np.linalg.norm(weights@triangle-xyz) < 1e-8
        angle_x,angle_y,angle_z = xyz@mesh.axes["reference"]
        assert abs(mesh.depth("reference",angle_y,angle_z)-angle_x) < 1e-8
        rows.append({"toward_temple_mm":u,"height_mm":mesh.height(center,u,0,-1),"barycentric":weights.tolist()})
    reported = crest["outward_above_own_chord_mm"]
    assert abs(rows[0]["height_mm"]-reported) < 1e-7 and rows[2]["height_mm"]-reported > .016
    maxima = {name:half_section_maximum(mesh,centers[name],sign) for name,sign in (("target",1),("reference",-1))}
    assert maxima["reference"]["toward_temple_mm"] == 0 and abs(maxima["reference"]["height_mm"]-rows[-1]["height_mm"]) < 1e-8
    target = section["target"]["nasal_crest"]
    assert abs(maxima["target"]["height_mm"]-target["outward_above_own_chord_mm"]) < 1e-8
    assert abs(maxima["target"]["toward_temple_mm"]-target["offset_from_center_mm"]) < 1e-8
    return {"reported_crest_mm":reported,"material_slot":0,"source_triangle":face,"polygon":11638,
            "same_visible_skin_samples":rows,"light_target_crest_mm":section["target"]["nasal_crest"]["outward_above_own_chord_mm"],
            "closed_half_section_maxima":maxima,
            "scope":"A higher interior point disproves the reported reference maximum on the continuous nasal half-line."}


def review():
    sessions = [natural("s01",BASE),natural("s02",PRODUCT)]
    return {"product":PRODUCT,"delivery_commit":"6233a2ff5f31704f415775f0962318ae863c262b","inventory":inventory(),
            "engineering":engineering(),"sessions":sessions,"next_study_counterexample":reference_crest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    result = json.dumps(review(),ensure_ascii=False,indent=2,allow_nan=False)+"\n"
    if args.output:
        args.output.write_text(result,encoding="utf-8",newline="\n")
    else:
        print(result,end="")
