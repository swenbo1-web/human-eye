"""Qualify the fixed Fengchi comparison and real edit in an isolated ordinary entry."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
import secrets
import sys
import traceback

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "m6_plugin_dent_measure_and_view_023"))
import run023 as route

RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-MEASURED-REFINE-AND-REVIEW-024"
PRIOR = RUNS / "M6-PLUGIN-LOCAL-REFINE-ENTRY-021-R1"
VISUAL = RUNS / "M6-PLUGIN-DENT-MEASURE-AND-VIEW-023"
SOURCE = VISUAL / "candidate_005/src"
SESSION = "fengchi-editable-024"
PRIOR_SHA = "2431b56bbc0b83281ae56577212a56ec2ae605a1bfd2f94672527aa146f6213b"
VISUAL_SHA = "807a716dd472d8b5c5425c6275cae97605ee0b40069bc7e1769077a0800100a3"
ORDER = ("front", "target_angle", "portrait")
REGISTRATION = "fixture/REGISTRATION.json"
BASELINE = "fixture/before.blend"
OLD_DRAFT = "runtime/primary_002/delivery/lift-r1-keep-001.blend"
OLD_IMAGES = "runtime/final_app_preflight_003/q09/pixels_01"
PILOT_COMPARE = "runtime/final_app_preflight_003/q09/QUALIFICATION.json"
write, read, pin, need = route.put, route.read, route.pin, route.need


def archive(folder, seal_hash):
    index = pin(folder / "RAW_INVENTORY.json")
    need(index["sha256"] == seal_hash, "Previous experiment seal changed")
    return index, {row["relative"]: row for row in read(Path(index["path"]))["files"]}


def take(folder, records, key):
    row = records[key]
    ref = pin(folder / key)
    need(ref["bytes"] == row["bytes"] and ref["sha256"] == row["sha256"], "Archived bytes changed")
    return ref


def prepare():
    target = ROOT / "wind_assets_001"
    target.mkdir(parents=True, exist_ok=False)
    first, r1 = archive(PRIOR, PRIOR_SHA)
    second, r2 = archive(VISUAL, VISUAL_SHA)
    base, old, reg = (take(PRIOR, r1, item) for item in (BASELINE, OLD_DRAFT, REGISTRATION))
    old_geometry = read(Path(take(PRIOR, r1, "runtime/primary_002/SELECTED.json")["path"]))["preview"]
    latest = take(VISUAL, r2, "view_settings/WIND_VISUAL.json")
    match = read(Path(take(VISUAL, r2, PILOT_COMPARE)["path"]))
    need(match["status"] == "pass" and all(x in match["views"][0]["images"] for x in ("front_preview", "portrait_preview")),
         "No actual client image proof for prior draft")
    need(match["views"][0]["body"]["base_geometry_sha256"] == old_geometry["base_geometry_sha256"]
         and match["views"][0]["body"]["evaluated_geometry_sha256"] == old_geometry["evaluated_geometry_sha256"],
         "Old actual before and draft geometry differ from the archived comparison")
    comparison = {}
    for item in ORDER:
        for state in ("before", "preview"):
            role = f"{item}_{state}"
            source = take(VISUAL, r2, f"{OLD_IMAGES}/{role}.png")
            need(source["sha256"] == match["views"][0]["images"][role]["sha256"], "Image is not the pinned old client state")
            end = "old" if state == "preview" else "baseline"
            path = target / f"{end}_{item}.png"
            comparison[role] = dict(match["views"][0]["images"][role], image=route.own_copy(source, path))
    manifest = {
        "status":"frozen",
        "asset":base,"old_draft":old,"registration":reg,"visual":latest,
        "previous_archives":[first,second],"past_images":comparison,
        "previous_geometry":{k:old_geometry[k] for k in (
            "base_geometry_sha256","evaluated_geometry_sha256","shape_key_coordinate_sha256",
            "maximum_displacement_mm","affected_control_vertices","strength")},
        "geometry_test":{
            "method":"lift_dent","primary":"moderate","weaker":"light","eligible_support":"unchanged R1 registration",
            "maximum_nonzero_preview_writes":3,"includes_restore_after_revert":True,
            "choose":"moderate if contact and fresh evaluated geometry pass; else light if it passes",
            "model_uses_independent_private_fresh_source":True,
            "known_target_depth":False,"position_is_screen_right_in_full_face":True,
        }
    }
    write(target / "PLAN.json", manifest)
    return pin(target / "PLAN.json")


def read_plan(path):
    result = read(route.repair.checked(pin(path)))
    need(result["status"] == "frozen", "Fengchi input wasn't frozen")
    for key in ("asset","registration","visual","old_draft"):
        route.repair.checked(result[key])
    for stamp in result["previous_archives"]:
        route.repair.checked(stamp)
    return result


def receipt(client, leaf, label, op, *, allow_error=False, **args):
    start = route.now()
    result, envelope = route.repair.r1.raw_call(client, op, **args)
    record = {"body":result,"client_error":envelope["isError"],"wall_ns":route.now()-start}
    clock = client.folder / f"{client.sequence:03}_CLOCK.json"
    record["clock"] = pin(clock)
    need(not envelope["isError"] or allow_error, f"Normal {op} did not succeed: {result.get('error')}")
    if op == "view_preview" and not envelope["isError"]:
        for row in result["images"]:
            captured = envelope["content"][row["content_index"]]
            need(captured["type"] == "image" and captured["mimeType"] == "image/png", "Missing actual image")
            pixels = b64decode(captured["data"], validate=True)
            target = leaf / f"{label}_{row['role']}.png"
            with target.open("xb") as out:
                out.write(pixels)
            need(sha256(pixels).hexdigest() == row["sha256"] and len(pixels)==row["bytes"], "Image payload not bound")
            need(route.repair.r1.read_dimensions(pixels)==[row["width"],row["height"]], "Image dimensions changed")
            row["file"] = pin(target)
    write(leaf / f"{label}.json", record)
    return result,envelope["isError"]


def review_trial(client, leaf, label, scope, strength, plan):
    extras = {"scope_ref":scope["scope_ref"],"edit":"lift_dent","direction":"surface_outward","strength":strength}
    draft, denied = receipt(client,leaf,label+"_PREVIEW","preview",allow_error=True,**extras)
    if denied:
        return {"technical_preview_refused":True,"reply":draft,"strength":strength}
    need(draft["status"] == "previewed" and draft["base_geometry_sha256"] == plan["previous_geometry"]["base_geometry_sha256"]
         and draft["shape_key_coordinate_sha256"] != plan["previous_geometry"]["shape_key_coordinate_sha256"]
         and draft["evaluated_geometry_sha256"] != plan["previous_geometry"]["evaluated_geometry_sha256"]
         and 0 < draft["maximum_displacement_mm"] <= scope["strength_caps_mm"][strength],
         "Trial is not a separate, bounded geometry from the original baseline")
    summary, _ = receipt(client,leaf,label+"_MEASURE","measure",scope_ref=scope["scope_ref"],preview_ref=draft["preview_ref"])
    need(summary["status"] == "target_depth_unknown" and summary["target_depth_mm"] is None and summary["writes"] == 0,
         "An unapproved target produced a measured ideal distance")
    review, _ = receipt(client,leaf,label+"_REVIEW","review",preview_ref=draft["preview_ref"])
    result = {"draft":draft,"review":review,"measurement":summary,"strength":strength}
    need(review["evaluated_geometry_sha256"] == draft["evaluated_geometry_sha256"], "Review changed evaluated geometry")
    seen, _ = receipt(client,leaf,label+"_VIEW","view_preview",preview_ref=draft["preview_ref"],view_set="complete")
    need(len(seen["images"]) == 6 and seen["base_geometry_sha256"] == draft["base_geometry_sha256"]
         and seen["evaluated_geometry_sha256"]==draft["evaluated_geometry_sha256"],"View did not show exact preview")
    checks = []
    for photo in seen["images"]:
        past = plan["past_images"][photo["role"]]
        need(photo["camera"]==past["camera"], "Current draft altered the established view")
        if photo["state"] == "before":
            with Image.open(Path(photo["file"]["path"])) as current, Image.open(route.repair.checked(past["image"])) as archived:
                same = current.convert("RGB").tobytes() == archived.convert("RGB").tobytes()
            checks.append({"role":photo["role"],"same_rgb":same})
    result.update(view=seen["images"],live_baseline_image_comparison=checks)
    return result


def board(leaf, chosen, plan):
    out = leaf / "blind"
    out.mkdir()
    candidate = {p["view"]: p for p in chosen["view"] if p["state"] == "preview"}
    figures = {}
    for role in ORDER:
        files = [route.repair.checked(item) for item in
                 (plan["past_images"][role+"_before"]["image"],plan["past_images"][role+"_preview"]["image"],candidate[role]["file"])]
        source = []
        for path in files:
            with Image.open(path) as png:
                source.append(png.convert("RGB"))
        sizes = {im.size for im in source}
        need(len(sizes)==1,"Cannot compare mismatched camera images")
        (width,height), = sizes
        figure = Image.new("RGB",(3*width + 44, height+38),"#ececec")
        draw=ImageDraw.Draw(figure)
        for i,im in enumerate(source):
            x=i*(width+22)
            figure.paste(im,(x,38))
            draw.text((x+12,12),("Reference capture","01","02")[i],fill="#222222")
        path = out/f"{role}.png"
        with path.open("xb") as stream:
            figure.save(stream,format="PNG")
        figures[role] = pin(path)
    return figures


def execute(generation, plan_path):
    plan = read_plan(plan_path)
    job = ROOT/generation
    job.mkdir(exist_ok=False)
    started = route.now()
    owner=None
    result={"status":"fail","start_ns":started,"model_sessions":0,"plan":pin(plan_path)}
    try:
        source = route.product()
        result["product"] = source["commit"]
        reg = read(route.repair.checked(plan["registration"]))
        gui = route.BASE.load_owner()
        gui.ASSET_SHAS = {plan["asset"]["sha256"]:"wind-owned-original"}
        support = gui.prepare()
        owner = gui.Owned(job/"native",plan["asset"],support,{"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        route.repair.prepare_owner(owner,job,reg["object_name"])
        baseline = route.BASE.probe(owner,job,"WIND_ORIGINAL",reg["object_name"])
        config = route.make_config(job,owner,plan,source,support)
        with route.repair.r1.client(job/"ordinary",config,source["identity"]) as client:
            write(job/"TOOLS.json",client.rpc("tools/list",{}))
            region = route.BASE.observe(client,reg)
            write(job/"REGION_REF.json",region)
            scope = route.BASE.edit(client,"bind",**route.BASE.scope_request(region,reg))
            write(job/"BOUND.json",scope)
            first = review_trial(client,job,"PRIMARY",scope,"moderate",plan)
            second = review_trial(client,job,"WEAKER",scope,"light",plan)
            for label,item in (("PRIMARY",first),("WEAKER",second)):
                if "review" not in item:
                    continue
                verdict = item["review"]["checks"]
                need(not any(verdict["hard_position_changes"].values()) and verdict["outside_support_changes"]==0
                     and verdict["authored_corner_normals_unchanged"], f"{label} touched geometry beyond authorized editing")
            result["primary_check"]=first.get("review",{}).get("checks",{}).get("status")
            result["weaker_check"]=second.get("review",{}).get("checks",{}).get("status")
            if "draft" in first and "draft" in second:
                need(first["draft"]["maximum_displacement_mm"] > second["draft"]["maximum_displacement_mm"],
                     "The same-root weaker trial did not decrease the peak")
                _, expired = receipt(client,job,"EXPIRED_PRIMARY","view_preview",allow_error=True,
                                      preview_ref=first["draft"]["preview_ref"])
                need(expired,"Old preview reference was accepted")
            if active := second.get("draft", first.get("draft")):
                restored,_ = receipt(client,job,"REVERTED","revert",preview_ref=active["preview_ref"])
                need(restored["base_evaluated_geometry_exact"]
                     and baseline==route.BASE.probe(owner,job,"WIND_RESTORED",reg["object_name"]), "Revert did not restore the same original")
            if "pass" not in (result["primary_check"],result["weaker_check"]):
                result["status"]="physical_gate_rejected"
                return result
            choice = first if result["primary_check"]=="pass" else second
            chosen = review_trial(client,job,"SELECTED",scope,choice["strength"],plan)
            need(chosen["review"]["checks"]["status"]=="pass"
                 and chosen["draft"]["shape_key_coordinate_sha256"] == choice["draft"]["shape_key_coordinate_sha256"],
                 "Recreated candidate did not match the checked draft")
            need(not list((job/"delivery").glob("*.blend")),"View-only calls created a delivery")
            operation = "wind-engineering-024"
            params = route.BASE.commit_request(chosen["draft"],chosen["review"],operation)
            saved,_ = receipt(client,job,"SAVED","commit",**params)
            artifact = pin(Path(saved["path"]))
            need(artifact["sha256"]==saved["saved_sha256"] and artifact["sha256"] not in (
                 plan["asset"]["sha256"],plan["old_draft"]["sha256"]), "Actual delivered file is not distinct")
        owner_pid = owner.pid
        result["gui_close"] = route.repair.r1.closed_owner(owner)
        owner = None
        with route.repair.r1.client(job/"ordinary_reopened",config,source["identity"]) as post:
            verified = route.repair.verify_after_close(post,job,{"operation_id":operation,"save_receipt":saved,
                "preview":chosen["draft"],"delivery":artifact,"vertices":scope["vertex_count"]},reg,owner_pid)
        result.update(status="pass",approved_engineering_scope=True,model_selection=False,delivery=artifact,
                      weak_peak_mm=second.get("draft",{}).get("maximum_displacement_mm"),
                      primary_peak_mm=first.get("draft",{}).get("maximum_displacement_mm"),
                      chosen_strength=chosen["strength"], chosen_peak_mm=chosen["draft"]["maximum_displacement_mm"],
                      chosen_vertices=chosen["draft"]["affected_control_vertices"],
                      chosen_coordinate_sha256=chosen["draft"]["shape_key_coordinate_sha256"],
                      reopen_pid=verified["verification"]["process"]["pid"],blind_boards=board(job,chosen,plan))
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"],flush=True)
    finally:
        if owner is not None:
            try:
                result["gui_close"] = route.repair.r1.closed_owner(owner)
            except Exception:
                result["cleanup_error"] = traceback.format_exc()
        result["end_ns"] = route.now()
        result["elapsed_s"] = (result["end_ns"]-started)/1e9
        for phase in ("ordinary","ordinary_reopened"):
            p = job / phase / "CLOSED.json"
            if p.is_file():
                result[f"{phase}_close"] = pin(p)
        write(job/"RESULT.json",result)
    return result


def reopened_render(generation, plan_path, saved_generation):
    plan = read_plan(plan_path)
    job = ROOT / generation
    job.mkdir(exist_ok=False)
    start = route.now()
    original_dir = ROOT / saved_generation
    archive = read(original_dir / "RESULT.json")
    chosen = read(original_dir / "SELECTED_VIEW.json")["body"]
    source = route.product()
    artifact = archive["delivery"]
    row = {**plan, "asset":artifact, "before":plan["asset"]}
    reg = read(route.repair.checked(plan["registration"]))
    gui = route.BASE.load_owner()
    gui.ASSET_SHAS = {artifact["sha256"]:"wind-reopened-editable"}
    support = gui.prepare()
    owner = None
    report = {"status":"fail", "source":artifact, "product":source["commit"], "started_ns":start}
    try:
        owner = gui.Owned(job/"native",artifact,support,{"cycle_id":ROOT.name,"status":"available","token":secrets.token_hex(16)})
        route.repair.prepare_owner(owner,job,reg["object_name"])
        config = route.make_config(job,owner,row,source,support)
        with route.repair.r1.client(job/"ordinary",config,source["identity"]) as client:
            selected,_ = receipt(client,job,"REOPEN_VIEW","view_preview",preview_ref="current",view_set="complete")
            verification,_ = receipt(client,job,"REOPEN_REVIEW","review",preview_ref="current")
            need(verification["status"]=="reviewed", "Could not verify reopened visual evidence")
            need(selected["evaluated_geometry_sha256"]==chosen["evaluated_geometry_sha256"]
                 and selected["base_geometry_sha256"]==chosen["base_geometry_sha256"],"Rendered independent geometry drifted")
            comparable=[]
            want = {p["role"]:p for p in chosen["images"]}
            for photo in selected["images"]:
                past = want[photo["role"]]
                need(photo["camera"] == past["camera"] and photo["evaluated_geometry_sha256"]==past["evaluated_geometry_sha256"],
                     "Independent reopen is not the selected same-camera draft")
                with Image.open(route.repair.checked(photo["file"])) as now, Image.open(route.repair.checked(past["file"])) as then:
                    exact_rgb = now.convert("RGB").tobytes()==then.convert("RGB").tobytes()
                need(exact_rgb,"Actual independent reopen pixels differ")
                comparable.append({"role":photo["role"],"camera_exact":True,"pixels_exact":True,
                    "png_bytes_exact":photo["file"]["sha256"]==past["file"]["sha256"]})
            need(len(comparable)==6,"Missing actual complete native images")
        report.update(status="pass",frame_matches=comparable,saved_proof=pin(original_dir/"RESULT.json"),
                      selected_input_sha256=artifact["sha256"],blind=False,model_sessions=0)
    except Exception:
        report["error"]=traceback.format_exc()
        print(report["error"],flush=True)
    finally:
        if owner is not None:
            try:
                report["gui_close"]=route.repair.r1.closed_owner(owner)
            except Exception:
                report["cleanup_error"]=traceback.format_exc()
        report["elapsed_ns"]=route.now()-start
        write(job/"RESULT.json",report)
    return report

if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage",choices=("freeze","execute","reopen_render"))
    cli.add_argument("--plan",type=Path,default=ROOT/"wind_assets_001/PLAN.json")
    cli.add_argument("--generation",default="wind_engineering_001")
    cli.add_argument("--runtime-source",type=Path,default=SOURCE)
    cli.add_argument("--saved-generation",default="wind_engineering_001")
    args = cli.parse_args()
    if args.stage=="freeze":
        print(prepare(),flush=True)
    else:
        route.ROOT,route.SOURCE,route.SESSION=ROOT,args.runtime_source.resolve(strict=True),SESSION
        route.connect_helpers()
        if args.stage=="execute":
            checked = execute(args.generation,args.plan)
        else:
            checked = reopened_render(args.generation,args.plan,args.saved_generation)
        print(checked["status"],flush=True)
