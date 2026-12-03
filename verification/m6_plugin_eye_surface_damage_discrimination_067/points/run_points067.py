"""Replay the eight ordinary 066 rays, then exercise native failure controls."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

from unittest.mock import patch


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
RAW = Path("D:/HumanEye/runs/M6-PLUGIN-EYE-SURFACE-DAMAGE-DISCRIMINATION-067/points")
PAST = RAW.parents[1] / "M6-PLUGIN-EYE-SURFACE-RECONSTRUCTION-066"
CHECK = "a2717b1d4d189651c252465e073768999d8ac560:verification/m6_eye_surface_066_review/NATIVE_READBACK.json"
RAYS = [[.38, .51], [.58, .54]]
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_surface_reconstruction_066"))
sys.path.insert(0, str(HERE.parents[1] / "m6_plugin_eye_surface_reconstruction_066/vision"))
import run066
import run_vision066 as vision


legacy_owner = vision.previous.run.OLD.BASE
vision.ROOT = RAW
need, pin, read = vision.need, vision.pin, vision.read


def put(path, value):
    vision.put(path, value)
    return pin(path)


def run(root, product_commit):
    root.mkdir(parents=True, exist_ok=False)
    changed = root / "candidate"
    run066.export_product(product_commit, changed)
    archived = PAST / "vision/candidate_001"
    source_a, source_b = archived / "src", changed / "src"
    reference = subprocess.check_output(["git", "-C", str(REPO), "show", CHECK])
    (root / "INDEPENDENT_066_READBACK.json").write_bytes(reference)
    independent = read(root / "INDEPENDENT_066_READBACK.json")
    frozen = PAST / "vision/rasters/physical_003/SUMMARY.json"
    receipts = {"plan": put(root / "EVIDENCE_PLAN.json", {"source": pin(frozen),
                    "independent_points": pin(root / "INDEPENDENT_066_READBACK.json"),
                    "truth_git_object": CHECK, "probe_positions": RAYS, "candidate": product_commit}),
                "slots": {}}

    def source_identity(source):
        return read(source.parent / "PRODUCT.json")["product"]

    for slot, case in read(frozen)["cases"].items():
        leaf = root / slot
        leaf.mkdir()
        start = perf_counter_ns()
        with patch.object(vision, "source_identity", source_identity):
            with vision.native_case(leaf, case, source_a) as (owner, config, media, _):
                before_cfg = read(config)
                old, newer = {}, {}
                for arm, source, results in (("A", source_a, old), ("B", source_b, newer)):
                    row = source_identity(source)
                    arm_cfg = deepcopy(before_cfg)
                    arm_cfg.update(project_root=str(source), expected_identity={"source_sha256": row["identity"]["source_sha256"]},
                                   state_file=str(leaf / (arm + "_STATE.json")), audit_file=str(leaf / (arm + "_AUDIT.jsonl")))
                    file = leaf / (arm + "_CONFIG.json")
                    put(file, arm_cfg)
                    rpc = run066.base.Client(leaf / arm, file, source)
                    try:
                        hello = rpc.initialize()
                        need(hello["_meta"]["human_eye"]["source_sha256"] == row["identity"]["source_sha256"],
                             "Ordinary source changed")
                        put(leaf / (arm + "_INITIALIZE.json"), hello)
                        catalog = rpc.rpc("tools/list", {})["tools"]
                        need(sum(tool["name"] == vision.TOOL for tool in catalog) == 1, "Missing ordinary point route")
                        put(leaf / (arm + "_TOOLS.json"), catalog)
                        points, _, stamp = ask(rpc, leaf, arm + "_ACTUAL", RAYS, media)
                        results.update(points=points, ordinary=stamp, clock=clock(rpc))
                        if arm == "B" and slot == "s01":
                            results["controls"] = controls(owner, rpc, leaf, arm_cfg, media, independent[slot])
                    finally:
                        rpc.close()

                expected = independent[slot]
                need(len(old["points"]) == len(newer["points"]) == len(expected) == 2, "Eight original rays not replayed")
                for old_point, point, match in zip(old["points"], newer["points"], expected, strict=True):
                    need(old_point["status"] == "unknown_native_triangle" and "source" not in old_point,
                         "Archived comparator did not reproduce original native error")
                    options = match["verified_options"]
                    need(len(options) == 1 and point["front_xy"] == match["xy"]
                         and point["first_front"]["polygon"] == match["polygon"], "Independent front polygon changed")
                    left, right = point["source"], options[0]
                    error = max(abs(a-b) for a,b in zip(left["barycentric"], right["independent_weights"], strict=True))
                    need(left["native_triangle"] == right["triangle"] and error < .0005
                         and left["world_closure_mm"] <= .002 and left["nearest_triangle_edge_mm"] > .002,
                         "Candidate native triangle failed independent old double readback")
                result = {"A": old, "B": newer, "verified_source_native_points": len(newer["points"])}
        result.update(wall_ns=perf_counter_ns()-start, owner_close=pin(leaf / "OWNER_EXIT.json"))
        receipts["slots"][slot] = put(leaf / "RESULT.json", result)
    receipts["verified"] = 8
    receipts["actual_model_sessions"] = 0
    print(put(root / "SUMMARY.json", receipts), flush=True)


def clock(rpc):
    return read(rpc.folder / f"{rpc.sequence:03}_CLOCK.json")


def ask(rpc, leaf, label, points, media, *, allowed_error=False):
    arguments = {"session_id": vision.SESSION, "case_id": vision.CASE,
                 "observation": {"view": "evidence", "points": points}}
    reply = rpc.rpc("tools/call", {"name": vision.TOOL, "arguments": arguments})
    if allowed_error and reply.get("isError") is True:
        value = vision.ARCHIVE.body(reply)
        need(not any(part["type"] == "image" for part in reply["content"]), "Rejected view still returned an image")
        images = []
    else:
        value, images = vision.images(reply, media, ("oblique_a", "oblique_b", "neutral"))
    picture_count = len(images)
    stamp = put(leaf / (label + ".json"), {"arguments": arguments, "value": value,
                "picture_blocks": picture_count, "is_error": reply.get("isError"), "clock": clock(rpc)})
    return value.get("point_checks", []), value, stamp


def controls(owner, rpc, leaf, cfg, media, hard):
    case = cfg["regional_modeling"]["cases"][vision.CASE]
    front = case["settings"]["views"]["front"]
    name = case["object_name"]
    native = legacy_owner.gui_qa(owner, "CONTROL_EDGE_NATIVE",
        control_code("edge", front, name, hard[0]["polygon"]), leaf)
    hit = json.loads(native.split("POINT067=")[-1])
    points, _, edge = ask(rpc, leaf, "CONTROL_REAL_EDGE", [hit["xy"]], media)
    point, = points
    need(point["status"] == "unknown_native_triangle" and "source" not in point,
         "A real shared triangle edge acquired a false native owner")
    native = legacy_owner.gui_qa(owner, "CONTROL_FOREGROUND_NATIVE",
        control_code("foreground", front, name, hard[0]["polygon"]), leaf)
    hit = json.loads(native.split("POINT067=")[-1])
    points, _, front_case = ask(rpc, leaf, "CONTROL_REAL_FOREGROUND", [RAYS[0]], media)
    point, = points
    need(hit["hit_object"] == "M6_067_owned_foreground" and point["status"] == "unknown_front_layer"
         and point["first_front"] == {"status":"foreground_or_different_object"} and "source" not in point,
         "A real foreground was incorrectly attributed to current skin")
    native = legacy_owner.gui_qa(owner, "CONTROL_FRAME_NATIVE",
        control_code("frame", front, name, hard[0]["polygon"]), leaf)
    hit = json.loads(native.split("POINT067=")[-1])
    _, value, frame = ask(rpc, leaf, "CONTROL_REAL_FRAME", [RAYS[0]], media, allowed_error=True)
    need(hit["prior"] != hit["current"] and "regional_registered_photos_geometry_or_pose_changed" in str(value),
         "A changed frame retained registered photos or ordinary evidence")
    return {"native_edge": edge, "owned_foreground": front_case, "changed_frame": frame}


def control_code(mode, view, name, polygon):
    script = (HERE / "native_negative067.py").read_text(encoding="utf8")
    inputs = f"run({mode!r}, {view!r}, {name!r}, {polygon!r}, {RAYS[0]!r})\n"
    return script + "\n" + inputs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("generation")
    cli.add_argument("commit")
    args = cli.parse_args()
    run(RAW / args.generation, args.commit)
