"""Run the old two-turn App carrier for the four frozen read-only Wind cases."""
from argparse import ArgumentParser
from base64 import b64decode
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import sys
import traceback
from unittest.mock import patch

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_refine_decision_argument_recovery_087" / "consumer"))
import app087 as previous

CONTRACT = "0c164256a232a510af262172b3a66eb9e4bfbf00"
OBJECT = "verification/m6_reference_shape_intent_088/CASEBOOK.json"
RAW = subprocess.check_output(["git", "show", f"{CONTRACT}:{OBJECT}"], cwd=HERE)
CASEBOOK = json.loads(RAW)
ROOT = previous.ROOT.parent / CASEBOOK["cycle_id"]
BASELINE = ROOT / "product_087/PRODUCT.json"
ORDER = tuple(f"{arm}_{preference}" for arm, preference in CASEBOOK["formal"]["order"])
ORIGINAL = CASEBOOK["baseline_wind"]["actual_087"]
ARMS = {slot: slot[0] for slot in ORDER}
STORAGE = {slot: f"s{index:02d}" for index, slot in enumerate(ORDER, start=1)}
BRIDGE = {**previous.BRIDGE, "cycle_id": CASEBOOK["cycle_id"]}
TOOL, NATIVE = previous.TOOL, previous.NATIVE
checked, need, pin, put, read, closed = previous.checked, previous.need, previous.pin, previous.put, previous.read, previous.prior.closed


def questions(slot):
    formal = CASEBOOK["formal"]
    return (formal["first_question"], formal["preferences"][slot.split("_")[1]])


def intake(slot, product):
    expected = CASEBOOK["m4_fixed"]
    need(previous.carrier.hook.COMMIT == expected["commit"] and previous.carrier.hook.SOURCE == expected["runtime_sha256"],
         "Inherited ordinary provider identity changed")
    with patch.object(previous, "ROOT", ROOT):
        case = previous.intake("wind_readonly_B", product)
    arm = ARMS[slot]
    normal = read(product)["product"]
    if arm == "A":
        need(normal["commit"] == CASEBOOK["baseline_product"] and
             normal["identity"]["source_sha256"] == CASEBOOK["stock_sources"]["source_sha256"],
             "Actual Wind baseline was not the frozen 087 product")
    scope = CASEBOOK["formal"]["shared_limits_per_session"]
    need(case["cap"] == scope["calls_shared"] == 18 and case["window_ns"] == scope["seconds_shared"] * 10**9 and
         case["new_trials"] == scope["new_strokes"] == 0 and not case["operator_m4"], "Current Wind lane is not the ordinary readonly lane")
    return {**case, "arm": arm, "preference": slot.split("_")[1]}


def actual_originals(raw, body, captured):
    expected = captured["wire"]["model_received_images"]
    received = []
    for part in raw["content"]:
        if part["type"] != "image":
            continue
        blob = b64decode(part["data"], validate=True)
        with Image.open(BytesIO(blob)) as image:
            image.load()
            need(part["mimeType"] == "image/png" and image.format == "PNG" and image.size == (1440, 1440),
                 "An actual App original changed format or size")
        received.append({"bytes": len(blob), "sha256": sha256(blob).hexdigest()})
    need([row["sha256"] for row in received] == expected,
         "The actual App inline photo bytes differ from the two real original photos")
    images = {row["sha256"]: row for row in body["originals"]}
    for row in received:
        issued = images[row["sha256"]]
        origin = pin(Path(issued["original_link"]))
        need(all(origin[k] == row[k] for k in ("bytes", "sha256")), "Actual inline photo differs from its ordinary source path")
        row["original"] = origin
        row["source"] = issued["source"]
    return received


def section_proof(body, frozen):
    shape = body["shape_evidence"]
    need(body["status"] == "regional_reference_compared" and body["writes"] == 0 and not body["geometry_edit_authorized"]
         and not body["observation_to_trial"]["candidates"] and shape["cross_draft_same_material"] == frozen["cross_draft"],
         "Actual App gained a transfer direction, edit capability or changed coverage")
    by_source = {}
    need([v["source"] for v in shape["sections_in_source_order"]] == ["current", "historical"],
         "Real input roles or source order changed")
    for row in shape["sections_in_source_order"]:
        key = row["source"]
        expected = frozen["sources"][key]
        section = row["section"]
        measured = [number for _, number in expected["trace_mm"] if number is not None]
        need(row["source_sha256"] == expected["source_sha256"] and row["image_ref"] == expected["image_ref"] and
             row["original_link"] == frozen["originals"][key] and section["anchor_pixel"] == expected["anchor_pixel"] and
             section["anchor_triangle"] == expected["anchor_face"] and section["skin_material_registered"] == expected["skin_material_registered"] and
             section["trace_mm"] == expected["trace_mm"] and section.get("missing_station_reasons", {}) == expected["missing_reasons"] and
             section["covered"] == len(measured) and section["stations"] == len(expected["trace_mm"]),
             "An original visible or unknown station, source or anchor changed")
        by_source[key] = row
    return {"by_source": by_source, "restoration": shape["cross_draft_same_material"]}


def profile_reply(leaf, ask, axis):
    frozen = ORIGINAL[axis]
    label = "ORDINARY_" + axis.upper()
    raw, body = ask(label, TOOL, frozen["request"])
    need(not raw["isError"], "The earlier actual ordinary request was not readable")
    media = actual_originals(raw, body, frozen)
    evidence = section_proof(body, frozen)
    path = leaf / (label + ".json")
    return {"ordinary_reply": pin(path), "media": media, "sections": evidence,
            "actual_reply_text_utf8_bytes": len(raw["content"][0]["text"].encode("utf-8"))}


def qualify(leaf, asset, ask, attachment):
    need(attachment is None and asset["mode"] == "wind", "Ordinary Wind QA cannot attach an example or switch modes")
    return {axis: profile_reply(leaf, ask, axis) for axis in ("toward_cheek", "screen_right")}


def qualify_complete(leaf, asset, ask, attachment):
    control = CASEBOOK["baseline_wind"]["complete_independent_profiles_control"]
    raw, value = ask("ORDINARY_FULL_HORIZONTAL_COUNTEREXAMPLE", TOOL, control["request"])
    need(attachment is None and not raw["isError"] and value["status"] == "regional_reference_compared" and
         value["writes"] == 0 and value["geometry_edit_authorized"] is False and
         not [row for row in raw["content"] if row["type"] == "image"],
         "Complete comparison produced a photo, edit or refusal")
    cross = value["shape_evidence"]["cross_draft_same_material"]
    need(cross["status"] == "unknown" and cross["repair_direction"] is None and
         cross["coverage"] == {"target": {"paired_same_material_location": 0, "attempted": 1},
                               "reference": {"paired_same_material_location": 0, "attempted": 81}},
         "Two complete own traces granted an unearned cross-draft mapping")
    difference = value["feature_comparison"]
    need(difference["status"] == "local_sections_only" and difference["unit"] == "mm" and
         abs(difference["target_minus_reference"] - control["descriptive_difference"]) < .008,
         "Complete independent profiles lost their ordinary descriptive comparison")
    for role, source in (("target", "current"), ("reference", "historical")):
        actual = value[role]["section"]
        expected = control["source_checks"][source]
        need(value[role]["source"] == source and actual["anchor_triangle"] == expected["anchor_face"] and
             actual["covered"] == actual["stations"] == len(actual["trace_mm"]) == 15 and
             all(offset == row[0] and height is not None and abs(height - row[1]) < .008
                 for (offset, height), row in zip(actual["trace_mm"], expected["rows"], strict=True)),
             "Real App complete profile does not match independent ordinary station evidence")
    intent = value["shape_evidence"].get("shape_intent")
    if asset["arm"] == "B":
        r = intent["restoration"]
        need(r["status"] == "unknown" and r["material_pair_coverage"] == cross["coverage"] and
             all(r[key] is None for key in ("restoration_direction", "target_surface", "displacement_mm")),
             "Candidate converted a describable difference into restoration advice")
    else:
        need(intent is None, "A complete profile received the candidate-only summary")
    return {"ordinary_reply": pin(leaf / "ORDINARY_FULL_HORIZONTAL_COUNTEREXAMPLE.json"),
            "feature_comparison": difference, "cross_draft": cross, "candidate_explanation": intent,
            "actual_photo_blocks": 0}


def execute(leaf, slot, asset, phase, ready=None, plan=None, *, qualification=qualify):
    frozen = questions(slot)
    with (patch.multiple(previous, ROOT=ROOT, BRIDGE=BRIDGE, questions=lambda mode: frozen),
          patch.object(previous.MODE, "initial_preflight", qualification)):
        return previous.execute(leaf, slot, asset, {}, phase, ready, plan)


def replay():
    recorded = previous.ROOT / "consumer/formal_001/wind_readonly_B"
    old = previous.CASEBOOK["formal"]["wind"]["questions"]
    need(questions("A_gentler") == tuple(old) and
         questions("A_gentler")[0] == questions("B_stronger")[0], "Frozen ordinary prompt drift")
    pairs = {}
    for axis, frozen in ORIGINAL.items():
        spec = frozen["wire"]
        wire = recorded / "service_wire" / str(spec["service_subdir"])
        result = {}
        for direction in ("IN", "OUT"):
            path = wire / (direction + ".jsonl")
            with path.open("rb") as stream:
                line, = (line for line in stream if str(json.loads(line).get("id")) == spec["rpc_id"])
            digest = sha256(line).hexdigest()
            need(digest == spec[direction.lower() + "_sha256"], "Old native raw wire changed")
            frame = json.loads(line)
            if direction == "IN":
                need(frame["params"]["arguments"] == frozen["request"], "Old real request ceased to match")
            else:
                reply = frame["result"]
                need(not reply["isError"] and len(reply["content"][0]["text"].encode("utf-8")) == spec["returned_text_bytes"],
                     "Old real service text bytes ceased to match")
                body = json.loads(reply["content"][0]["text"])
                section_proof(body, frozen)
                actual_originals(reply, body, frozen)
            result[direction] = {"path": pin(path), "line_sha256": digest}
        pairs[axis] = result
    return {"status": "passed", "casebook_sha256": sha256(RAW).hexdigest(), "old_actual_wire": pairs,
            "new_model_turns": 0, "new_scene_calls": 0}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("replay", "qualify", "complete"))
    parser.add_argument("generation")
    parser.add_argument("--slot", choices=ORDER)
    parser.add_argument("--product", type=Path)
    args = parser.parse_args()
    need(re.fullmatch(r"[a-z0-9_]+", args.generation), "Use a fresh isolated evidence generation")
    generation = ROOT / "consumer" / args.generation
    if args.phase == "replay":
        generation.mkdir(parents=True, exist_ok=False)
        try:
            print(put(generation / "SUMMARY.json", replay()))
        except Exception:
            put(generation / "FAILURE.json", {"status": "failed", "traceback": traceback.format_exc(), "new_model_turns": 0})
            raise
    else:
        leaf = generation / args.slot
        result = execute(leaf, args.slot, intake(args.slot, args.product), "preflight",
                         qualification=qualify_complete if args.phase == "complete" else qualify)
        raise SystemExit(0 if result["status"] == "client_preflight_pass" and
                         not result.get("submission_audit_failed") and closed(leaf, result) else 1)
