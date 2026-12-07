"""Run actual App reads or one licensed/readonly natural 089 question on a fresh gallery."""
from argparse import ArgumentParser
from base64 import b64decode
from contextlib import nullcontext
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
from threading import RLock
from time import perf_counter_ns
import traceback
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_reference_shape_intent_088" / "consumer"))
sys.path.insert(0, str(HERE.parent / "engineering"))
import app088 as last
import relay089

old_app = last.previous
prior, carrier, MODE = old_app.prior, old_app.carrier, old_app.MODE
old, production, relay = old_app.old, old_app.production, old_app.relay
NATIVE, M4, TOOL = old_app.NATIVE, old_app.M4, old_app.TOOL
need, pin, checked, put, read, closed = last.need, last.pin, last.checked, last.put, last.read, last.closed
CONTRACT = "5939ffc11d83e0447a852f4c4b044d6e0493b600"
OBJECT = "verification/m6_skin_material_correspondence_089/CASEBOOK.json"
DOC = "docs/M6_PLUGIN_LOCAL_SURFACE_CORRESPONDENCE_089_TASK.md"
RAW = subprocess.check_output(["git", "show", f"{CONTRACT}:{OBJECT}"], cwd=HERE)
BOOK = json.loads(RAW)
ROOT = last.ROOT.parent / BOOK["cycle"]
BASELINE = ROOT / "product_087/PRODUCT.json"
ORDER = ("holdout", "plane")
STORAGE = {"holdout": "s01", "plane": "s02"}
TEXT = subprocess.check_output(["git", "show", f"{CONTRACT}:{DOC}"], cwd=HERE).decode("utf-8")
PROMPTS = tuple(line[2:] for line in TEXT.splitlines() if line.startswith("> "))
BRIDGE = {**old_app.BRIDGE, "cycle_id": BOOK["cycle"]}
CONTINUITY = "reindexed_intact_faces_or_interior_fans"
PROFILE = ("same_index", "reordered", "retessellated", "holdout", "wind", "plane")
TRUSTED_GEOMETRY = {"reordered", "retessellated", "holdout"}


def intake(specimen, arm, product, gallery, history=None, plane_observation=None):
    case = "wind" if specimen in {"wind", "plane"} else "artec"
    primary = read(gallery)["cases"][case]["sources"]["current"]
    asset = pin(Path(primary["source"]["path"]))
    need(asset == primary["source"], "The actual current asset is not the current original in the fresh gallery")
    selected = read(product)["product"]
    if arm == "A":
        need(selected["commit"] == BOOK["accepted_geometry_baseline"], "089 A was not the fixed ordered-geometry baseline")
    need(carrier.hook.COMMIT == last.CASEBOOK["m4_fixed"]["commit"] and
         carrier.hook.SOURCE == last.CASEBOOK["m4_fixed"]["runtime_sha256"], "The inherited real M4 provider changed")
    if case == "artec":
        need(history is not None, "Artec requires its actual evaluated donor archive")
    return {"case": case, "specimen": specimen, "arm": arm, "gallery": pin(gallery), "asset": asset,
            "registration": {"object_name": primary["object_name"]}, "product": pin(product),
            "session": "same-side-restoration-076" if case == "artec" else "same-side-wind-076",
            "history": pin(history) if history else None, "plane_observation": plane_observation,
            "operator_m4": case == "artec", "reinspection": case == "artec",
            "continuity": arm == "B" and specimen in TRUSTED_GEOMETRY,
            "reviewed_draft_decision": True, "continuation_actions": True, "observation_to_trial": True,
            "new_strokes": int(case == "artec"), "window_ns": 480_000_000_000, "cap": 18}


def configure(leaf, owner, support, source, identity, lane):
    from ordinary089 import configure as native_configure

    result, session = native_configure(
        leaf, owner, source, identity, lane["gallery"], lane["case"], lane["arm"],
        history=lane["history"],
        continuity=lane["continuity"],
        plane_observation=lane["plane_observation"],
    )
    need(session == lane["session"], "Ordinary App uses a different scene/session registration from native 089")
    cfg = read(result)
    local = cfg["local_refine"]
    guide = local["guided_reference"]
    guide["continuation_actions"] = guide["observation_to_trial"] = guide["reviewed_draft_decision"] = True
    if lane["case"] == "artec":
        measured = local["expression_repair"].get("same_side_history", {}).get("material_continuity")
        need((measured == CONTINUITY) == lane["continuity"] and local["trial_limits"] == {"attempts": 1, "strengths": ["moderate"]},
             "Ordinary fixture changed its verified continuity or one medium trial")
    else:
        need("expression_repair" not in local, "Read-only 089 subject unexpectedly has an editable registration")
    path = leaf / "ARMED_APP_089.json"
    put(path, cfg)
    return path


def face_request(lane, box, feature="horizontal_relief", *, view="front", details="points", include=True):
    sources = read(checked(lane["gallery"]))["cases"][lane["case"]]["sources"]
    views = {role: doc["views"][view] for role, doc in sources.items()}
    request = {"op": "compare_reference", "session_id": lane["session"], "feature": feature,
               "target": {"image_ref": views["current"]["image_ref"], "box": box},
               "reference": {"image_ref": views["historical"]["image_ref"], "box": box},
               "measurement_detail": details, "include_originals": include}
    if lane["case"] == "artec":
        request["preserve"] = ["lower_lid", "contralateral_eye", "other_skin"]
    return request


def media_proof(reply, body, expected):
    actual = []
    by_source = {v["image_ref"]: v for v in body["originals"] if v.get("content_index") is not None}
    for index, part in enumerate(reply["content"]):
        if part["type"] != "image":
            continue
        blob = b64decode(part["data"], validate=True)
        file_hash = sha256(blob).hexdigest()
        row, = (v for v in by_source.values() if v["content_index"] == index)
        original = pin(Path(row["original_link"]))
        need(part["mimeType"] == "image/png" and file_hash == original["sha256"] == row["sha256"] and
             len(blob) == original["bytes"], "App inline original diverged from its live gallery file")
        with Image.open(BytesIO(blob)) as image:
            image.load()
            need(image.format == "PNG" and list(image.size) == row["size"], "App original changed image format or size")
        actual.append({"image_ref": row["image_ref"], "source": row["source"], "actual_app_original": original})
    need({v["image_ref"] for v in actual} == (set(expected) if expected is not None else set()),
         "Actual App changed the request's two source photographs or explicit suppression")
    return actual


def comparison(leaf, ask, label, request):
    reply, body = ask(label, TOOL, request)
    need(not reply["isError"] and body["status"] == "regional_reference_compared" and
         body["writes"] == 0 and body["geometry_edit_authorized"] is False,
         "Ordinary comparison did not really observe and remain read-only")
    wanted = [request[role]["image_ref"] for role in ("target", "reference")] if request.get("include_originals") else None
    photos = media_proof(reply, body, wanted)
    proof = {"ordinary": pin(leaf / (label + ".json")), "photos": photos,
             "pairs": {side: body[side]["coverage"] for side in ("target", "reference")},
             "feature": body["feature_comparison"], "repair_direction": body["repair_direction"],
             "reply_text_utf8_bytes": len(reply["content"][0]["text"].encode("utf-8"))}
    return proof, body


def qualify(leaf, lane, ask):
    specimen = lane["specimen"]
    if lane["case"] == "artec":
        boxes = BOOK["planning_source_probe"]["public_front_boxes"]
        observed = {}
        for group, box in boxes.items():
            request = face_request(lane, box, include=group=="changed")
            proof, value = comparison(leaf, ask, "ORDINARY_" + group.upper(), request)
            if lane["continuity"]:
                need(bool(value["target"]["material_points"]) and bool(value["reference"]["material_points"]),
                     "Opt-in ordinary App cannot see per-grid material evidence")
            expect_any = lane["continuity"] or specimen == "same_index"
            need(all((side["paired_same_material_location"] > 0) == expect_any for side in proof["pairs"].values()),
                 "Baseline/reindexed Ax and B predicates disagree on actual material coverage")
            observed[group] = proof
        return observed
    if specimen == "wind":
        args = last.ORIGINAL["toward_cheek"]["request"]
        proof, value = comparison(leaf, ask, "ORDINARY_WIND", {**args, "include_originals": True})
    else:
        from ordinary089 import PLANE_BOX

        request = face_request(lane, PLANE_BOX)
        proof, value = comparison(leaf, ask, "ORDINARY_PLANE", request)
    cross = value["shape_evidence"]["cross_draft_same_material"]
    need(cross["repair_direction"] is None and cross["status"] == "unknown" and
         all(v["paired_same_material_location"] == 0 for v in proof["pairs"].values()) and
         not value["observation_to_trial"]["candidates"], "Readonly surface got counterfeit interior continuity")
    return {"readonly_comparison": proof, "unknown_material": cross}


def stage_front(leaf, lane):
    view = read(checked(lane["gallery"]))["cases"][lane["case"]]["sources"]["current"]["views"]["front"]
    original = view["file"]
    source = checked(original)
    target = leaf / "work/current-front.png"
    with target.open("xb") as sink:
        sink.write(source.read_bytes())
    copy = pin(target)
    need(copy["sha256"] == original["sha256"] and copy["bytes"] == original["bytes"],
         "The user picture was not copied from the real side-shifted current capture")
    with Image.open(target) as image:
        need(image.format == "PNG" and image.size == (1440, 1440), "Actual new current user photo is not the fixed front format")
    return copy, {"actual_gallery_original": original, "actual_frame": view["image_ref"], "attachment": copy}


def stage_m4(owner, leaf, source, connector, lane, *, m4_owner):
    current = read(checked(lane["gallery"]))["cases"][lane["case"]]["sources"]["current"]
    view = current["views"]["front"]
    checked(view["file"])
    need(view["crop"] is None and view["full_resolution"] == [1440, 1440],
         "Paired observation requires the fresh frozen full front and its camera")
    # Change just the engineer's expected 082 fixture hash. Stock M4, native
    # visual identity, camera assertions and paired per-call guard stay intact.
    with patch.object(carrier.hook, "PNG", view["file"]["sha256"]):
        return carrier.hook.stage_m4(owner, leaf, source, connector, lane, m4_owner=m4_owner)


def execute(leaf, slot, lane, phase, ready=None, plan=None):
    leaf.mkdir(parents=True, exist_ok=False)
    start = perf_counter_ns()
    formal = phase == "formal"
    need(not formal or (slot in ORDER and lane["arm"] == "B" and slot == lane["specimen"] and len(PROMPTS) == 2),
         "Formal 089 slot/source leaked into operator rehearsal")
    prompts = (PROMPTS[ORDER.index(slot)],) if formal else ()
    mode = relay089.EDITABLE if lane["case"] == "artec" else relay089.READONLY
    result = {"status": "failed", "slot": slot, "phase": phase, "arm": lane["arm"], "case": lane["case"],
              "specimen": lane["specimen"], "mode": mode, "turns": [], "count_actual_turns": 0,
              "candidate": lane["product"], "plan": plan}
    input_path = leaf / "OWNED_INPUT.json"
    put(input_path, {"cases": {slot: lane}})
    driver = SimpleNamespace(ROOT=ROOT, SESSION=lane["session"], configure=configure)
    providers = {NATIVE, M4} if lane["operator_m4"] else {NATIVE}
    actors = RLock()
    meter = carrier.meter078.SecondTurnObserver(leaf, lambda db, t, msg: relay.stock.app_observe(db, t, msg, providers))
    image = None

    def observe(ledger, stamp, event):
        with actors:
            meter(ledger, stamp, event)

    def route(work, config, python, server):
        return relay089.command(work, config, python, server, mode)

    try:
        with (patch.multiple(carrier, ROOT=ROOT, CASEBOOK=BRIDGE, CAP=18, WINDOW_NS=lane["window_ns"]),
              patch.object(old, "ROOT", ROOT), patch.object(old.host, "target", driver),
              patch.multiple(old.host, SLOTS={"s01": slot}, CAP=18), patch.object(MODE, "CAP", 18),
              patch.multiple(production, relay=relay.stock.m6, CAP=18),
              patch.multiple(relay.counter, CAP=18, observe=observe),
              patch.multiple(carrier.relay, command=route, initialize=relay.initialize),
              patch.object(MODE, "make_routes", carrier.make_routes), patch.object(MODE, "state_audit", carrier.relay.audit),
              patch.object(MODE.prior, "phase_scope", prior.scope),
              old.host.owned(leaf, "s01", checked(lane["product"]), input_path) as (owner, source, actual, config, subject)):
            before = result["native_before"] = old.host.proof(owner, source, subject, leaf, "NATIVE_BEFORE_APP")
            companion = carrier.owned_m4(leaf, owner, lane) if lane["operator_m4"] else nullcontext()
            with companion as m4:
                with MODE.ordinary(leaf, owner, source, actual["product"], config, lane, result, stage_m4,
                                   m4, "preflight") as (ask, _, app, opened, catalog, ledger):
                    published = catalog[NATIVE][TOOL]["inputSchema"]["properties"]["op"]
                    offered = set(published.get("enum", [published.get("const")]))
                    need(set(catalog) == providers and ("preview" in offered) == (mode == relay089.EDITABLE),
                         "Ordinary actual App scope drifted on fresh physical fixture")
                    if ready:
                        need(catalog == read(checked(ready["opened"]["catalog"])), "Formal catalogue differs from actual 089 App preflight")
                    if formal and slot == "holdout":
                        image, photo = stage_front(leaf, lane)
                        result["front_attachment"] = put(leaf / "FRONT_ATTACHMENT.json", photo)
                    if formal:
                        carrier.dispatch(leaf, app, opened, catalog, ledger, owner, result, prompts, actors, meter, image)
                    else:
                        result["preflight"] = qualify(leaf, lane, ask)
            result["native_after"] = old.host.proof(owner, source, subject, leaf, "NATIVE_AFTER_APP")
            if not formal or mode == relay089.READONLY:
                need(before == result["native_after"] and not list((leaf / "delivery").glob("*.blend")),
                     "Readonly or qualification scene really changed")
        result["status"] = ("client_preflight_pass" if not formal else "turns_completed" if len(result["turns"]) == 1
                            and result["turns"][0]["status"] == "pass" else "incomplete")
    except Exception:
        result["failure"] = traceback.format_exc()
    finally:
        try:
            result["count_actual_turns"] = old_app.submitted(leaf, result, prompts, image, None)
            if image and result["count_actual_turns"]:
                result["actual_model_user_front"] = MODE.actual_attachment(leaf, image)
        except Exception:
            result["submission_audit_failed"] = traceback.format_exc()
        if (leaf / "BUDGET.sqlite").is_file():
            try:
                nested = carrier.budget083.snapshot(leaf / "BUDGET.sqlite")
                nested["stock_wires"] = [pin(p) for p in sorted((leaf / "inside_m4").glob("*/*")) if p.is_file()]
                result["native_business"] = put(leaf / "INTERNAL_M4_BUSINESS.json", nested)
            except Exception:
                result["native_business_audit_failed"] = traceback.format_exc()
        result["wall_ns"] = perf_counter_ns()-start
        put(leaf / "RESULT.json", result)
    print(slot, result["status"], result.get("failure", result.get("submission_audit_failed", "")), flush=True)
    return result


def was_closed(leaf, row):
    return closed(leaf, {**row, "mode": "wind" if row["case"] == "wind" else "end_to_end"})


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("--specimen", choices=PROFILE, required=True)
    cli.add_argument("--arm", choices=("A", "B"), required=True)
    cli.add_argument("--product", type=Path, required=True)
    cli.add_argument("--gallery", type=Path)
    cli.add_argument("--history", type=Path)
    cli.add_argument("--pair-index", type=Path)
    cli.add_argument("--pair-entry", type=Path)
    args = cli.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Use a fresh private qualification generation")
    if args.pair_index or args.pair_entry:
        entry = read(args.pair_index)["pairs"][args.specimen] if args.pair_index else read(args.pair_entry)
        gallery = checked(entry["gallery"])
        history = checked(entry["history_solver"]) if entry.get("history_solver") else None
        observation = entry.get("observation")
    else:
        gallery, history, observation = args.gallery, args.history, None
    working = ROOT / "consumer" / args.generation / args.specimen
    row = execute(working, args.specimen, intake(args.specimen, args.arm, args.product, gallery,
                                                history, observation), "preflight")
    raise SystemExit(0 if row["status"] == "client_preflight_pass" and not row.get("submission_audit_failed") and was_closed(working, row) else 1)
