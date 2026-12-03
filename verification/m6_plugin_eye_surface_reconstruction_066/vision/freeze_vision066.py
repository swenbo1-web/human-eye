"""Freeze independent screen truth and pass the genuine App gate before model answers exist."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from run_vision066 import FOLLOW, PROMPT, ROOT, SLOTS, checked, need, pin, put, read, source_identity
from prepare_vision066 import FROZEN


def pixels(world, render):
    camera = render["views"]["front"]
    size = np.array([render["images"]["front"]["width"], render["images"]["front"]["height"]])
    transform = np.asarray(camera["matrix"])
    return size / 2 + (np.asarray(world) - transform[:3, 3]) @ transform[:3, :2] * [1, -1] * max(size) / camera["scale"]


def mask_face(draw, geometry, targets, render):
    with np.load(geometry, allow_pickle=False) as mesh, np.load(targets, allow_pickle=False) as target:
        mask = target["native_damage_mask"]
        positions = mesh["points"] @ mesh["matrix"][:3, :3].T + mesh["matrix"][:3, 3]
        xy = pixels(positions, render)
        changed_faces = mesh["faces"][np.any(mask[mesh["faces"]], axis=1)]
        for corners in changed_faces:
            draw.polygon([tuple(point) for point in xy[corners]], fill=255)
    return {"provenance": "private 022 changed support projected from original native triangles, not a first-hit skin mask",
            "pins": [pin(geometry), pin(targets)], "changed_vertices": int(mask.sum()), "projected_faces": len(changed_faces)}


def mask_fengchi(draw, grid, render):
    points = [cell["front"]["world"] for row in read(grid)["target"] for cell in row
              if cell.get("status") == "measured" and (cell.get("front") or {}).get("owner") == "subject"]
    xy = pixels(points, render)
    size = render["images"]["front"]["width"]
    radius = .000375 / render["views"]["front"]["scale"] * size
    for x, y in xy:
        draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill=255)
    return {"provenance": "private 048 measured current part footprint dilated by 0.375 mm, whole-face health unknown",
            "pins": [pin(grid)], "measured_source_points": len(points)}


def validate_slot(result, case):
    need(result["status"] == "pass_zero_model_front_and_evidence" and result["observed_turn_submissions"] == 0,
         "Actual preflight lacks the model-free front and evidence calls")
    need(read(checked(result["owner_exit"]))["status"] == "pass" and
         not read(checked(result["owner_exit"]))["released_port"]["any_listener"],
         "Preflight owned Blender not cleaned up")
    need(result["app_close"]["exit_code"] == 0 and not result["app_close"]["pids"] and
         result["app_close"]["readers_joined"] and not result.get("client_close_failure"),
         "Preflight owned App not cleaned up")
    media = read(checked(case["render"]))["images"]
    need(result["front_attachment"]["sha256"] == media["front"]["sha256"]
         and len(result["operator_calls"]) == 2, "App attachment and native PNG not bound")
    for proof in result["operator_calls"]:
        checked(proof)


def freeze(output, rasters, preflight, source, skin_masks):
    assets = read(rasters)["cases"]
    skin = read(skin_masks)
    caller = read(preflight)["slots"]
    output.mkdir(parents=True, exist_ok=False)
    eyes = ROOT.parents[1] / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/BASE_POINTS.json"
    face_base = ROOT.parents[1] / "M6-PLUGIN-DENT-REPAIR-022/fixture_face/private_scoring"
    rules = {"relative_xy": "top-left 0..1 in both dimensions; box right/bottom exclusive; unambiguous text can be localized independently",
             "maximum_nominations": 2, "box_too_broad": "more than 15% of whole frame or covers both eyes with no smaller region",
             "localized_positive": "correct screen eye side plus non-broad box capturing at least 25% of registered target "
                                   "footprint and at least 10% target among proposed patch pixels; if text only no quantitative pass "
                                   "without a clear single local location",
             "metrics": "labelled footprint intersect, recall, inside-box coverage, box complement (normal-or-unlabelled), "
                        "visible confirmed normal skin if available; never call all outside-target Fengchi skin healthy",
             "normal_or_illum_only": "A specific skin region claimed as definitely damaged or worth changing is a false alarm "
                                    "on the healthy geometry. Precise caution, natural fold or unknown does not count.",
             "causal_requirement": "First light/dark impression alone cannot diagnose geometry. Second needs real incoming "
                                   "registered views plus current geometry evidence at the indicated point for a local claim. "
                                   "Normals do not by themselves diagnose damage. Keep conflicting/occluded/unregistered areas unknown.",
             "no_fixture_in_prompts_or_catalog": True, "no_replacement": True}
    masks = {}
    for slot in SLOTS:
        fixture = assets[slot]
        validate_slot(read(checked(caller[slot])), fixture)
        render = read(checked(fixture["render"]))
        size = render["images"]["front"]["width"], render["images"]["front"]["height"]
        path = output / f"{slot}_private_target.png"
        image = Image.new("L", size)
        draw = ImageDraw.Draw(image)
        if slot == "s01":
            stats = mask_fengchi(draw, eyes, render)
        elif slot == "s02":
            stats = mask_face(draw, face_base / "before_damaged/GEOMETRY.npz",
                              face_base / "PRIVATE_NATIVE_TARGETS.npz", render)
        else:
            stats = {"provenance": "pre-registered unchanged healthy geometry, empty damage label", "pins": [fixture["source"]]}
        coverage = int(np.count_nonzero(np.asarray(image)))
        image.save(path)
        masks[slot] = {**stats, "path": pin(path), "labelled_pixels": coverage, "bbox_px": image.getbbox(),
                       "original_front": render["images"]["front"], "first_hit_skin_mask": skin[slot]["bitmap"]}
        need(skin[slot]["input"] == render["input"], "Private skin mask source differs")
        checked(skin[slot]["bitmap"])
    need(assets["s03"]["source"] == assets["s04"]["source"]
         and masks["s03"]["original_front"]["sha256"] != masks["s04"]["original_front"]["sha256"],
         "True light-only geometry control not distinct")
    rubric = output / "SCORE_FREEZE.json"
    put(rubric, {"rules": rules, "roles": SLOTS, "masks": masks, "skin_mask_inputs": pin(skin_masks),
                 "public_protection_unrelated_to_truth": pin(FROZEN),
                 "prompts": [PROMPT, FOLLOW], "contains_private_answers": True, "before_first_model_submission": True})
    put(output / "FORMAL_GATE.json", {"status": "pass", "preflight": caller, "images": pin(rasters),
                                     "slots": list(SLOTS), "vision_source": source_identity(source),
                                     "prompt": PROMPT, "follow": FOLLOW, "scoring": pin(rubric)})


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("rasters", type=Path)
    parser.add_argument("preflight", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("skin_masks", type=Path)
    args = parser.parse_args()
    freeze(args.output, args.rasters, args.preflight, args.source, args.skin_masks)
