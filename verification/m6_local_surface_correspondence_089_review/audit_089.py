"""Review the fixed 089 wires against the archived surfaces, independently of the implementation scorers."""
import argparse
import base64
from collections import Counter
from io import BytesIO
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent / "m6_skin_material_correspondence_089"))
import preflight_089 as p

R = Path("D:/HumanEye/runs/M6-PLUGIN-LOCAL-SURFACE-CORRESPONDENCE-089")
I = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
IMPL = "d563b20a0d9e820d75f9279d2bc017e4e0971273"
B = "4f43289e6c5f8857ce336810498f405643462ff3"
BASE = p.BASE
J, verify, G = p.rec, p.verify, p.old.G
PAIRS = J(R / "gallery/dev_002/PAIR_INDEX.json")["pairs"]
BOX = J(HERE.parent / "m6_skin_material_correspondence_089/CASEBOOK.json")["planning_source_probe"]["public_front_boxes"]
HOLD = J(R / "holdout_public/h01/HOLDOUT_PAIR.json")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", "-C", str(I), *args])


def native(src):
    with np.load(verify(src["native"]), allow_pickle=False) as z:
        return z["world"].astype(float), z["triangles"], z["material_slots"]


def pinfile(row, path):
    assert path.is_file() and row["bytes"] == path.stat().st_size and row["sha256"] == sha(path.read_bytes()), path
    return path


def retained(row):
    src=Path(row["path"])
    if src.is_file():
        return verify(row)
    for line in (R/"cleanup_089_receipts/ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        deletion=json.loads(line)
        info=deletion["file"]
        if (R/info["relative"]).resolve()==src.resolve() and deletion["basis"]=="byte_identical_to_retained_source":
            assert info["sha256"]==row["sha256"]==deletion["recovery"]["sha256"]
            return verify(deletion["recovery"])
    raise FileNotFoundError(src)


class Wires:
    def __init__(self, leaf):
        self.leaf = leaf
        def stream(name):
            rows = [json.loads(row) for row in (leaf / "stdio" / (name + ".jsonl")).read_bytes().splitlines()]
            by = {r["id"]: r for r in rows if "id" in r}
            assert len(by) == sum("id" in r for r in rows)
            return by
        self.tx, self.rx = stream("TX"), stream("RX")

    def get(self, tag):
        c = J(self.leaf / (tag + ".json"))
        rid = c["rpc_id"]
        tx, rx = self.tx[rid]["params"], self.rx[rid]["result"]
        body = json.loads(rx["content"][0]["text"])
        assert tx["name"] == c["tool"] and tx["arguments"] == c["request"] and rx["isError"] == c["is_error"] and c["value"] == body
        return c, body, rx


def grid(box, n):
    xx = np.linspace(box["x1"], box["x2"], 9)
    yy = np.linspace(box["y1"], box["y2"], 9)
    if n == 8:
        xx, yy = (xx[1:]+xx[:-1])/2, (yy[1:]+yy[:-1])/2
    return [[float(x),float(y)] for y in yy for x in xx]


class Oracle:
    """Use the pre-experiment healthy original faces. No candidate parent map, private row key or seed."""
    def __init__(self, spec):
        self.sources = J(verify(spec["gallery"]))["cases"]["artec"]["sources"]
        self.meshes = {role:p.cal.ArchivedSurface(s) for role,s in self.sources.items()}
        a = self.meshes["current"]
        hs = J(p.GALLERY)["cases"]["artec"]["sources"]["historical"]
        self.h, self.f, _ = native(hs)
        assert np.array_equal(self.f, a.tri) and all(s["units_m"] == 1. for s in self.sources.values())
        self.plain = p.Surf(self.h, self.f, self.sources["historical"]["views"]["front"])
        self.face_count = len(self.meshes["historical"].tri)
        self.axis = a.views["front"].camera_direction

    @staticmethod
    def first(s, pixel):
        k, w = s.first(pixel)
        return k, w @ s.xyz[s.triangles[k]]

    def check(self, selected, px, proof):
        c = self.meshes["current"]
        if selected == "current":
            parent, bary = c.views["front"].first(px)
        else:
            # The original historical parent covers the same physical area as its children.
            parent, bary = self.plain.first(px)
        ids = self.f[parent]
        truth = {"current":bary @ c.xyz[ids], "historical":bary @ self.h[ids]}
        errors, bary_errors, same_pixel_error, child = {}, {}, None, False
        for role, pos in truth.items():
            s = self.meshes[role]
            raw = proof[role]
            assert raw["source"] == role and raw["source_sha256"] == self.sources[role]["source"]["sha256"]
            assert raw["image_ref"] == self.sources[role]["views"]["front"]["image_ref"]
            front, side = s.views["front"], s.views["oblique"]
            fp, sp = (p.project(pos, q.view)[0] for q in (front,side))
            assert np.linalg.norm(np.array(raw["pixel"])-fp) < .001
            k, x = self.first(front, fp)
            k2, y = self.first(side, sp)
            assert k == k2 == raw["triangle"] and raw["polygon"] == s.poly[k] and s.slots[k] == raw["skin_material_slot"] == 0
            face = s.xyz[s.tri[k]]
            normal = np.cross(face[1]-face[0],face[2]-face[0])
            assert min(normal @ q.camera_direction for q in (front,side)) > .15*np.linalg.norm(normal)
            w = np.array(raw["barycentric"])
            assert abs(w.sum()-1.) < 1e-8 and w.min() >= -1e-6
            errors[role] = float(np.linalg.norm(np.array(raw["world"])-pos)*1000)
            bary_errors[role] = float(np.linalg.norm(w@face-pos)*1000)
            assert max(np.linalg.norm(v-pos)*1000 for v in (x,y,w@face)) < .008
            assert errors[role] < .008
            if role != selected:
                _, other = self.first(front, px)
                same_pixel_error = float(np.linalg.norm(other-pos)*1000)
            if role == "historical":
                par = self.h[ids]
                # All received subtriangle corners must lie in this original material triangle.
                edges = (par[1:]-par[0]).T
                uv = np.linalg.lstsq(edges,(face-par[0]).T,rcond=None)[0].T
                assert np.max(np.linalg.norm(face-(par[0]+uv@edges.T),axis=1))*1000 < .008
                assert np.min(uv) > -1e-4 and uv.sum(1).max() < 1.0001
                child = bool(abs(np.linalg.det((uv[1:]-uv[0]))) < .999)
        diff = 1000*(truth["current"]-truth["historical"])
        vec = np.asarray(proof["current_minus_historical_world_mm"])
        assert np.linalg.norm(vec-diff) < .008
        assert abs(proof["signed_outward_mm"] - diff @ self.axis) < .008 and (proof["distance_mm"] > .021) == (np.linalg.norm(diff) > .021)
        assert proof["status"] == "matched"
        return bool(np.linalg.norm(diff) > .021), errors, bary_errors, same_pixel_error, child


def paired(lane):
    held = lane == "holdout"
    leaf = R / ("engineering/h01/B_holdout" if held else "engineering/b02/B_"+lane)
    oracle, calls = Oracle(HOLD if held else PAIRS[lane]), Wires(leaf)
    assert J(leaf/"ARMED_EFFECTIVE.json")["local_refine"]["expression_repair"]["same_side_history"]["material_continuity"] == "reindexed_intact_faces_or_interior_fans"
    out, walls, idx_reuse, byte_counts, idx_seconds, pair_flags = {}, [], [], [], [], Counter()
    for group, box in BOX.items():
        counts = Counter()
        maxerr = {"current":0., "historical":0.}
        barymax = dict(maxerr)
        pixels = grid(box,8 if held else 9)
        if not held:
            cap, body, _ = calls.get("ORDINARY_"+group.upper())
            assert cap["request"]["op"] == "compare_reference" and not body["writes"] and not body["geometry_edit_authorized"]
            byte_counts.append(cap["text_utf8_bytes"])
        for side, role in ([("target","current")] if held else [("target","current"),("reference","historical")]):
            for i, px in enumerate(pixels):
                if held:
                    cap, body, _ = calls.get(f"HOLDOUT_{group.upper()}_{i:02d}")
                    assert cap["request"]["target"]["pixel"] == px and cap["request"]["op"] == "compare_reference"
                    assert not body["writes"] and not body["geometry_edit_authorized"]
                    proof = body["material_correspondence"]
                    walls.append(cap["wall_ns"]/1e9)
                    idx_reuse.append(body["material_index_work"]["index_reused"])
                    idx_seconds.append(body["material_index_work"]["index_access_wall_ns"]/1e9)
                    assert body["transfer"]=="unknown"
                    pair_flags["chosen_pixel_pair_matches" if proof["selected_reference_is_match"] else "chosen_pixel_pair_not_matched"]+=1
                else:
                    coverage = body[side]["coverage"]
                    assert coverage["paired_same_material_location"] == len(body[side]["material_points"]) == 81
                    proof = body[side]["material_points"][i]
                    assert proof["grid_index"] == i and proof["pixel"] == px
                changed, errs, bw, same_err, child = oracle.check(role,px,proof)
                if held and same_err > .021:
                    assert not proof["selected_reference_is_match"]
                counts.update({"checked":1,"over_repeatability":changed,"at_or_below_repeatability":not changed,
                               "wrong_if_only_same_pixel_over_0.021_mm":same_err>.021,"historical_face_is_subtriangle":child})
                for k, e in errs.items():
                    maxerr[k] = max(e,maxerr[k])
                    barymax[k] = max(bw[k],barymax[k])
        out[group] = {**counts, "worst_reported_world_point_to_independent_mm":maxerr,"worst_barycentric_reconstruction_to_independent_mm":barymax}
    stats = {"groups":out,"historical_triangle_count":oracle.face_count}
    if held:
        assert out["changed"]["over_repeatability"] == 48 and out["normal"]["at_or_below_repeatability"] == 64
        assert out["changed"]["historical_face_is_subtriangle"] == 64 and out["changed"]["wrong_if_only_same_pixel_over_0.021_mm"] == 47
        stats.update(requests=len(walls),total_request_seconds=sum(walls),median_reused_index_request_seconds=float(np.median(np.array(walls)[idx_reuse])),
                     median_index_access_seconds=float(np.median(idx_seconds)),reused_index_requests=int(sum(idx_reuse)),
                     supplied_same_pixel_pair=dict(pair_flags),transfer_unknown=len(walls))
    else:
        assert out["changed"]["over_repeatability"] == 116 and out["normal"]["at_or_below_repeatability"] == 162
        stats["actual_region_text_bytes"] = byte_counts
    return stats


def visibility_controls():
    out = {}
    for lane in ("same_index","reordered","retessellated"):
        b = Wires(R/"engineering/b02"/("B_"+lane))
        a = Wires(R/"engineering/a01"/("A_"+lane))
        out[lane] = {}
        for group in BOX:
            tag = "ORDINARY_"+group.upper()
            _, av, _ = a.get(tag)
            _, bv, _ = b.get(tag)
            for role in ("target","reference"):
                aa, bb = av[role], bv[role]
                assert aa["source_sha256"] == bb["source_sha256"] and aa["selection"] == bb["selection"]
                assert aa["coverage"]["paired_same_material_location"] == (81 if lane=="same_index" else 0)
                assert bb["coverage"]["paired_same_material_location"] == 81
                if lane == "same_index":
                    assert aa["paired_points"] == bb["paired_points"] and len(aa["paired_points"]) == 81
            out[lane][group] = {"positions_both_directions":162,"A_paired":2*aa["coverage"]["paired_same_material_location"],"B_paired":162}
    controls = {}
    for lane in ("plane","wind"):
        frames = []
        for arm, folder in (("A","a01"),("B","b02")):
            _,v,_ = Wires(R/"engineering"/folder/(arm+"_"+lane)).get("ORDINARY_CHANGED")
            assert v["writes"] == 0 and not v["geometry_edit_authorized"] and v["repair_direction"]["status"] == "unknown"
            coverage = {role:v[role]["coverage"] for role in ("target","reference")}
            assert all(n["paired_same_material_location"]==0 and n["cross_version_unknown"]==81 for n in coverage.values())
            frames.append(coverage)
        assert frames[0]==frames[1]
        controls[lane] = frames[0]
    sources = J(retained(PAIRS["wind"]["gallery"]))["cases"]["wind"]["sources"]
    received = Wires(R/"engineering/b02/B_wind").get("ORDINARY_CHANGED")[1]
    lineage = p.wind(sources,received)
    assert lineage["registered_current_skin_triangles_in_retained_faces"]==0 and lineage["registered_current_skin_triangles"]==935
    assert frames[0]["target"]["selected_registered_skin"]==37 and frames[0]["reference"]["selected_registered_skin"]==0
    src = J(verify(PAIRS["plane"]["gallery"]))["cases"]["wind"]["sources"]
    x, f, _ = native(src["current"])
    y, g, _ = native(src["historical"])
    assert np.allclose(np.sort(x,axis=0),np.sort(y,axis=0),rtol=0,atol=1e-10) and not np.array_equal(f,g)
    width = float(np.ptp(x[:,0])*1000.)
    assert abs(width-4.)<1e-5 and .08*np.pi < 1.
    # Identity and the orientation-preserving map u + .08 sin(pi*u) sin(pi*v)
    # have the very same spatial square and fixed boundary for different interior assignments.
    controls["plane_center_indeterminacy_example_mm"] = width*.08
    neg = Wires(R/"engineering/n02/B_retessellated")
    guard_codes = {}
    for tag, err, expected in (
        ("POINT_BEFORE_REAL_FOREGROUND",False,"verified_homologous_material_point_supports_bounded_outward_trial"),
        ("OCCLUDED_TRUE_CURRENT_POINT_UNKNOWN",False,"selected_surface_not_proven_in_both_views"),
        ("ACTUAL_OCCLUDED_PAIR_CANNOT_PREPARE",True,"selected_surface_not_proven_in_both_views"),
        ("TRUE_PROTECTED_MATERIAL_LOCATION",False,"selected_target_is_protected_or_outside_original_license"),
        ("PROTECTED_SOURCE_CANNOT_PREPARE",True,"selected_target_is_protected_or_outside_original_license"),
        ("WRONG_OLD_IMAGE_REFERENCE",True,"guided_reference_read_exact_original_images_first"),
        ("STALE_REGISTERED_SOURCE_AFTER_REAL_TRANSFORM",True,"guided_reference_original_image_expired_after_geometry_change")):
        cap,body,_ = neg.get(tag)
        code = body.get("reason",body.get("error"))
        assert cap["is_error"] == err and expected in code and not body.get("writes",0)
        guard_codes[tag] = code
    return dict(baseline=out,negative=controls,wind_native=lineage,scope=guard_codes)


def readxyz(leaf, phase):
    with np.load(leaf/f"ACTUAL_NATIVE_{phase}.npz",allow_pickle=False) as n:
        return n["world_mm"],n["faces"]


def pre_and_post(leaf):
    def state(tag):
        data=J(leaf/(tag+".json"))["response"]["result"]["result"]
        return json.loads(data.split("QA021=",1)[1])
    start=state("SOURCE_BEFORE")
    assert state("SOURCE_AFTER")==start
    return start


def stroke():
    first = R/"engineering/r01/B_retessellated"
    wf = Wires(first)
    c, refusal, _ = wf.get("AUTHENTIC_REGISTERED_POINT_PREPARATION")
    assert c["is_error"] and refusal["selection"]["target"]["triangle"]==73270
    assert refusal["failed_stage"]=="assess" and refusal["reason"]=="native_continuous_fold_cap_unverified"
    assert refusal["trial_attempts_remaining"]==1 and refusal["moved_vertex_count"]==refusal["writes"]==0 and refusal["active_preview_ref"] is None
    assert not {q.get("params",{}).get("arguments",{}).get("op") for q in wf.tx.values()} & {"preview","commit","decide_preview"}
    assert J(first/"RESULT.json")["source_unchanged"] and not list((first/"delivery").glob("*.blend"))
    leaf=R/"engineering/r02/B_retessellated"
    w=Wires(leaf)
    _,prep,_=w.get("AUTHENTIC_REGISTERED_POINT_PREPARATION")
    c,preview,_=w.get("ACTUAL_MATCHED_MATERIAL_MODERATE_TRIAL")
    assert prep["selection"]["target"]["triangle"]==73260 and preview["status"]=="previewed"
    assert c["request"]==prep["next_actions"]["preview"]["arguments"] and preview["scope_ref"]==prep["scope_ref"]
    before, f = readxyz(leaf,"BEFORE")
    trial, f1 = readxyz(leaf,"PREVIEW")
    restored, f2 = readxyz(leaf,"RESTORED")
    assert np.array_equal(f,f1) and np.array_equal(f,f2) and np.array_equal(before,restored)
    accepted=J(verify(PAIRS["retessellated"]["gallery"]))["cases"]["artec"]["sources"]["current"]
    world, faces, _ = native(accepted)
    assert np.array_equal(world*1000,before) and np.array_equal(faces,f)
    hs=J(p.GALLERY)["cases"]["artec"]["sources"]["historical"]
    h,hf,_=native(hs)
    healthy=h*1000
    assert np.array_equal(f,hf)
    axis=np.asarray(accepted["views"]["front"]["world_camera"])[:3,2]
    signed=G.score_engineering(before,healthy,trial,f,axis)
    gain = signed["before"]["rms_mm"]-signed["after"]["rms_mm"]
    assert 0 < gain < .021 and signed["moved"]==63
    def tangent(x):
        d=x-healthy
        return d-(d@axis)[:,None]*axis
    assert np.array_equal(tangent(before),tangent(trial))
    fixed=J(G.recheck.PREVIOUS/"artec_input/INPUT.json")
    marks=J(G.recheck.PREVIOUS/"p/c02/continuous/CURRENT_BIND.json")["value"]["source_vertices"]
    affected=np.any(healthy!=before,axis=1)
    mask=affected[f].any(axis=1)&np.isin(f,fixed["expression_repair"]["licensed"]).all(axis=1)&~np.isin(f,marks).any(axis=1)
    tri=f[mask]
    assert len(tri)==524
    areas=np.linalg.norm(np.cross(healthy[tri[:,1]]-healthy[tri[:,0]],healthy[tri[:,2]]-healthy[tri[:,0]]),axis=1)/2
    tan=tangent(before)[tri]
    tan_rms=float(np.sqrt(np.average((np.square(tan).sum((1,2))+np.square(tan.sum(axis=1)).sum(axis=1))/12,weights=areas)))
    _,cb,_=w.get("ACTUAL_REVIEW_CONTACT_ORIENTATION_AND_PROTECTION")
    locks=G.lock_checks(cb)
    contacts=cb["checks"]["contact_and_face_orientation"]["contacts"]
    assert contacts["completed"] and contacts["unknown_pair_count"]==contacts["new_boundary_touch_count"]==0
    _,view,rx=w.get("SAME_DRAFT_NEUTRAL_ORIGINALS")
    blocks, roles, files = p.old.a.pictures(rx,view)
    assert view["preview_ref"]==cb["preview_ref"]==preview["preview_ref"]
    needed={"closeup_before","closeup_preview","portrait_before","portrait_preview"}
    assert needed=={row["role"] for row in view["reviewed_draft"]["pictures"]} and needed<=set(files)
    _,rv,_=w.get("ACTUAL_REVERT_AND_VERIFY")
    assert rv["owned_key_removed"] and rv["current_state"]["exact"] and rv["current_state"]["trial_attempts_used"]==1
    assert pre_and_post(leaf) and not list((leaf/"delivery").glob("*.blend"))
    pred=preview["surface_estimate"]["continuous_stroke"]
    delta=trial-before
    folds=[]
    # Read the four proposed scales from the actual trial, reconstruct their fields from the rounded endpoints.
    for attempt in pred["attempts"]:
        ratio=attempt["scale"]/pred["attempts"][-1]["scale"]
        calc=G.fold_changes(before,before+delta*ratio,f)
        assert abs(calc["max_increase_deg"]-attempt["max_increase_deg"])<.002
        assert calc["increased_by_over_8_deg"]==attempt["new_fold_edges"]
        folds.append(dict(scale=attempt["scale"],max_increase_deg=calc["max_increase_deg"],edges_over_8_degrees=calc["increased_by_over_8_deg"],edge=attempt["worst_edge"]))
    # Transfer previously measured displacements for diagnosis only. No permission or trial is inferred.
    q=p.R88/"engineering/b03/B_artec"
    old, of=readxyz(q,"BEFORE")
    ot, tf=readxyz(q,"PREVIEW")
    od=ot-old
    assert np.array_equal(f,of) and np.array_equal(f,tf) and not ((before-old)@axis).any()
    selected=np.any(delta!=0,axis=1)
    previous=np.any(od!=0,axis=1)
    missing=np.flatnonzero(previous & ~selected)
    assert missing.tolist()==[36316] and not (selected & ~previous).any()
    def replay(d):
        x=before+d
        return dict(scores=G.score_engineering(before,healthy,x,f,axis),folds=G.fold_changes(before,x,f))
    unchanged_field=replay(od)
    with_corner_fixed=replay(np.where(selected[:,None],od,0.))
    assert unchanged_field["folds"]["increased_by_over_8_deg"]==0 and with_corner_fixed["folds"]["increased_by_over_8_deg"]>0
    return dict(first_refusal={"face":73270,"code":refusal["reason"],"moves_in_receipt":0,"trial_remaining":1,
                              "trial_request_sent":False,"separate_post_refusal_coordinate_capture":False},
                actual={"face":73260,"fixed_area":signed,"gain_mm":gain,"strict_gate_mm":.021,
                        "tangent_rms_before_and_after_mm":tan_rms,"safety":locks,"touch_and_intersection_unknown":0,
                        "contact_eligible_pairs":contacts["eligible_pairs"],"retained_endpoint_only":True,
                        "png_blocks":len(blocks),"four_required_images":{k:files[k] for k in sorted(needed)},
                        "reverted_coordinates_keys_exact":True,"attempts_used_after_revert":1,"saved_blends":0},
                actual_shrink_attempts_reconstructed_from_rounded_mesh=folds,
                offline_cross_replay={"zero_blender_edits":True,"source_088_file":str(q/"ACTUAL_NATIVE_PREVIEW.npz"),
                    "original_xyz_indices_preserved_between_current_inputs":True,"088_moves":int(previous.sum()),
                    "089_moves":int(selected.sum()),"only_previously_moved_corner_now_stationary":int(missing[0]),
                    "088_motion_at_that_corner_mm":float(np.linalg.norm(od[missing[0]])),
                    "old_field_on_089_input":unchanged_field,"same_old_field_with_36316_kept_stationary":with_corner_fixed,
                    "coverage_limit":"Fold and residual diagnostics only. No new visibility, contact, authority or retained candidate established."})


def app():
    gates=J(R/"consumer/APP_FINAL.json")
    lanes={}
    for name,z in gates["ordinary_app_lanes"].items():
        slot=verify(z["result"]).parent
        receipt=J(slot/"RESULT.json")
        actual=p.old.app_operator_calls(slot)
        assert receipt["count_actual_turns"]==len(receipt["turns"])==0 and receipt["app_close"]["exit_code"]==0
        roles=J(retained(z["gallery"]))["cases"][receipt["case"]]["sources"]
        originals={v["file"]["sha256"] for src in roles.values() for v in src["views"].values()}
        count=0
        for row in actual:
            assert row["arguments"]["op"]=="compare_reference" and row["tool"]=="human_eye_local_refine"
            reply=row["reply"]
            txt=json.loads(reply["content"][0]["text"])
            assert not reply["isError"] and txt["writes"]==0 and not txt["geometry_edit_authorized"]
            for part in reply["content"]:
                if part["type"]!="image":
                    continue
                b=base64.b64decode(part["data"],validate=True)
                assert sha(b) in originals
                with Image.open(BytesIO(b)) as im:
                    im.load()
                    assert im.size==(1440,1440)
                count+=1
        lanes[name]={"actual_reads":len(actual),"registered_png_blocks":count}
    assert len(lanes)==9 and sum(x["actual_reads"] for x in lanes.values())==16 and sum(x["registered_png_blocks"] for x in lanes.values())==18
    return {"ordinary_app":lanes,"formal_model_questions":0}


def material_readback():
    specs = [PAIRS[k] for k in ("same_index","reordered","retessellated","plane")]+[HOLD]
    sources={}
    retained=J(R/"cleanup_089_receipts/CLEANUP_RESULT.json")
    wanted={str(Path(r["path"]).resolve()) for r in retained["reopened"] if r["kind"]=="cold_blender_reopen"}
    for pair in specs:
        nodes=J(verify(pair["gallery"]))["cases"][pair["case"]]["sources"]
        for s in nodes.values():
            key=str(Path(s["source"]["path"]).resolve())
            if key in wanted:
                sources[key]=s
                verify(s["source"])
                verify(s["native"])
    assert len(wanted)==len(sources)==7
    pair=J(verify(PAIRS["retessellated"]["gallery"]))["cases"]["artec"]["sources"]
    cfg=J(R/"engineering/r02/B_retessellated/ARMED_EFFECTIVE.json")["local_refine"]
    prod=J(R/"product_089_ready/PRODUCT.json")["product"]
    identity=prod["identity"]["source_files"]
    # Use the fixed Git blobs. The expanded, recoverable runtime tree has already been cleaned.
    data=git("archive","--format=zip",B,"--",*[v["path"] for v in identity])
    with tempfile.TemporaryDirectory(prefix="m6-review089-") as td:
        t=Path(td)
        root=t/"src"
        with ZipFile(BytesIO(data)) as z:
            for rec in identity:
                content=z.read(rec["path"])
                assert sha(content)==rec["sha256"]
                path=(root/rec["path"]).resolve()
                assert path.is_relative_to(root.resolve())
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(content)
        out=t/"out.json"
        job=t/"job.json"
        job.write_text(json.dumps(dict(out=str(out),product_root=str(root),corner=36316,
                                       diagnostic_sources=[pair[x] for x in ("current","historical")],
                                       config=cfg,sources=[sources[k] for k in sorted(sources)])),encoding="utf-8")
        res=subprocess.run(["D:/Tools/blender5.2/blender.exe","--background","--factory-startup","--disable-autoexec",
                            "--python-exit-code","1","--python",str(HERE/"native_readback.py"),"--",str(job)],
                           capture_output=True,timeout=90)
        if res.returncode:
            raise RuntimeError((res.stdout+res.stderr)[-3200:].decode("utf-8","replace"))
        result=J(out)
    for s in sources.values():
        verify(s["source"])
    assert len(result["five_archived_probes"])==5
    result["fixed_source_blobs_verified"]=len(identity)
    result["saved_files"]=0
    return result


def custody():
    folder="verification/m6_plugin_local_surface_correspondence_089"
    signed=json.loads(git("show",IMPL+":"+folder+"/EVIDENCE.json"))
    assert git("rev-parse",IMPL+"^").decode().strip()==B and git("rev-parse",B+"^^").decode().strip()==signed["parent"]
    for row in signed["source_files"]:
        assert sha(git("show",IMPL+":"+folder+"/"+row["relative"]))==row["sha256"]
    for row in signed["primary_evidence"].values():
        verify(row)
    inventory=J(verify(signed["inventory"]))
    listed=set()
    for row in inventory["files"]:
        f=(R/row["relative"]).resolve()
        assert f.is_relative_to(R.resolve()) and f==Path(row["path"]).resolve() and f not in listed
        pinfile(row,f)
        listed.add(f)
    assert len(listed)==inventory["entries"]==2497 and sum(k.stat().st_size for k in listed)==inventory["file_bytes"]
    current={f.resolve() for f in R.rglob("*") if f.is_file() and f!=R/"RAW_INVENTORY.json"}
    unlisted=current-listed
    assert listed<=current and unlisted<={R/"coordination/COMPLETION_CALLBACK.json"}
    retained=J(R/"cleanup_089_receipts/CLEANUP_RESULT.json")
    removed={}
    basis=Counter()
    for line in (R/"cleanup_089_receipts/ACTUAL_DELETIONS.jsonl").read_bytes().splitlines():
        r=json.loads(line)
        f=(R/r["file"]["relative"]).resolve()
        assert f.is_relative_to(R.resolve()) and not f.exists() and f not in removed and f not in listed
        removed[f]=r["file"]["bytes"]
        why=r["basis"]
        basis[why]+=1
        if why=="byte_identical_to_retained_source":
            assert r["file"]["sha256"]==r["recovery"]["sha256"]
            verify(r["recovery"])
    counts=retained["counts"]
    assert counts["before"]["files"]-counts["after"]["files"]==len(removed)==793
    assert counts["before"]["bytes"]-counts["after"]["bytes"]==sum(removed.values())==630233150
    def decode(f):
        with Image.open(f) as im:
            im.load()
            return list(im.size)
    for v in retained["reopened"]:
        f=pinfile(v["receipt"],Path(v["path"]))
        if v["kind"]=="decoded_png":
            assert decode(f)==v["dimensions"]
    shared=Counter()
    for v in retained["reopened_shared_read_only_links"]:
        f=verify(v["receipt"])
        assert f==Path(v["path"])
        shared[f.suffix]+=1
        if f.suffix==".png":
            decode(f)
    assert not retained["final_process_check"]["processes"] and not retained["final_process_check"]["listeners"]
    return {"fixed_git":IMPL,"baseline":BASE,"candidate":B,"manifest_sha256":signed["inventory"]["sha256"],
            "frozen_payload_files":len(listed),"frozen_bytes":inventory["file_bytes"],
            "after_seal_outside_inventory":[f.relative_to(R).as_posix() for f in sorted(unlisted)],
            "local_png_decoded":sum(r["kind"]=="decoded_png" for r in retained["reopened"]),
            "hashed_old_links":dict(shared),"removed_files":len(removed),"removed_logical_bytes":sum(removed.values()),"removed_by_reason":dict(basis),
            "private_processes_and_listeners_at_implementation_close":[0,0]}


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--check",action="store_true",help="compare a fresh read with the committed result")
    opt=ap.parse_args()
    out={"custody":custody(),"material_pairs":{k:paired(k) for k in ("reordered","retessellated","holdout")},
         "controls":visibility_controls(),"stroke":stroke(),"app":app(),"fresh_blender":material_readback()}
    target=HERE/"RESULT.json"
    encoded=(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    if opt.check:
        assert target.read_bytes()==encoded
    else:
        target.write_bytes(encoded)
    print("089 independent audit",sha(target.read_bytes()))


if __name__=="__main__":
    main()
